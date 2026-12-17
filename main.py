import os
import re
import uuid
import asyncio
import hashlib
from contextlib import asynccontextmanager
from typing import Optional
import uvicorn
from fastapi import FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from config.config import RequestObject
from StockPrism.components.agent import agent, build_agent, is_agent_configured, get_effective_llm_config
from StockPrism.utils.logger import get_logger
from StockPrism.api.market import router as market_router
from StockPrism.api.signals import router as signals_router
from StockPrism.api.threads import router as threads_router
from StockPrism.storage.database import db_manager
from StockPrism.storage.migrator import run_migrations
from StockPrism.storage.checkpointer import init_checkpointer, close_checkpointer
from StockPrism.storage.repository import StorageRepository
from StockPrism.storage.locks import get_thread_lock, release_thread_lock_if_empty

logger = get_logger(__name__)
HEX_64_REGEX = re.compile(r"^[0-9a-fA-F]{64}$")

SYSTEM_PROMPT = (
    "You are a professional stock market analyst. For every user query, determine "
    "which specific tool can provide the needed data. Be targeted and efficient: call only the "
    "1-2 tools directly required to answer the specific question (e.g. price, profile, news, or technical signals), "
    "rather than chaining multiple redundant tools. If the user does not provide an exact stock ticker, "
    "use get_ticker to resolve it first. Always use the resolved ticker symbol for subsequent tool calls. "
    "When asked about technical setups, moving averages, RSI, MACD, or whether a stock is a BUY CANDIDATE / SELL CANDIDATE / HOLD / AVOID, "
    "call get_technical_signals to obtain the deterministic mathematical calculations and transparent rules. "
    "Never invent, hallucinate, or alter technical indicator values or generate arbitrary confidence percentages; "
    "faithfully report and explain the structured evidence, risks, and invalidation levels provided by the engine. "
    "If any tool returns an error, times out, or indicates no data is available, do NOT retry the same "
    "tool with variations or fabricate data; simply explain what was found and what was unavailable. "
    "Provide clear, concise, and structured answers."
)


class _UnloadedError(Exception):
    """Sentinel exception type before runtime LLM classes are lazily loaded."""


_chat_runtime = None
_warmup_task: Optional[asyncio.Task] = None


def _load_chat_runtime_sync(checkpointer=None):
    global _chat_runtime
    if _chat_runtime is None:
        from langchain_core.messages import HumanMessage, AIMessageChunk
        from langgraph.errors import GraphRecursionError
        from openai import RateLimitError

        _chat_runtime = (HumanMessage, AIMessageChunk, GraphRecursionError, RateLimitError)
    if checkpointer is not None:
        built_agent = build_agent(checkpointer=checkpointer, system_prompt=SYSTEM_PROMPT)
        agent.set_agent(built_agent)
        logger.info("Durable agent checkpointer initialized successfully.")
    return _chat_runtime


async def _background_warmup(checkpointer):
    try:
        # Yield immediately so FastAPI/Uvicorn finishes startup and binds port first
        await asyncio.sleep(0)
        await asyncio.to_thread(_load_chat_runtime_sync, checkpointer)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.warning(f"Background agent warmup encountered an error: {exc}")


async def _ensure_chat_runtime():
    if _warmup_task is not None and not _warmup_task.done():
        await _warmup_task
    if _chat_runtime is None:
        return await asyncio.to_thread(_load_chat_runtime_sync, None)
    return _chat_runtime


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for application database, migrations, and LangGraph checkpointer."""
    global _warmup_task
    logger.info("Initializing Stock Prism storage and checkpointer...")
    try:
        await db_manager.initialize()
        await run_migrations(db_manager)
        checkpointer = await init_checkpointer(db_manager)

        # Warm up heavy LLM/LangGraph imports and agent graph asynchronously
        # so the HTTP server begins listening within ~1 second.
        _warmup_task = asyncio.create_task(_background_warmup(checkpointer))
    except Exception as e:
        logger.critical(f"Database/checkpointer initialization failed: {e}", exc_info=True)
        await db_manager.close()
        raise SystemExit(1) from e

    yield

    logger.info("Closing database and checkpointer connections...")
    if _warmup_task is not None and not _warmup_task.done():
        _warmup_task.cancel()
        try:
            await _warmup_task
        except asyncio.CancelledError:
            pass
    _warmup_task = None
    try:
        await close_checkpointer()
    except Exception as e:
        logger.error(f"Error closing checkpointer: {e}")
    try:
        await db_manager.close()
    except Exception as e:
        logger.error(f"Error closing database manager: {e}")


app = FastAPI(title="Stock Prism API", version="1.0.0", lifespan=lifespan)

# Mount Routers
app.include_router(market_router, prefix="/api/market", tags=["market"])
app.include_router(signals_router, prefix="/api/signals", tags=["signals"])
app.include_router(threads_router, prefix="/api/threads", tags=["threads"])

# --------------------------------------------------------------------------------
# CORS Configuration
# --------------------------------------------------------------------------------
default_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
env_origins = os.getenv("CORS_ORIGINS", "")
if env_origins.strip():
    allowed_origins = [orig.strip() for orig in env_origins.split(",") if orig.strip()]
else:
    allowed_origins = default_origins

allow_credentials = "*" not in allowed_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------------------------------------
# Langfuse Observability Initialization
# --------------------------------------------------------------------------------
langfuse_client = None
langfuse_pk = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
langfuse_sk = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
langfuse_host = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com").strip()

if langfuse_pk and langfuse_sk:
    try:
        from langfuse import Langfuse

        langfuse_client = Langfuse(
            public_key=langfuse_pk,
            secret_key=langfuse_sk,
            host=langfuse_host,
        )
        logger.info("Langfuse tracing enabled.")
    except Exception as exc:
        logger.warning(f"Failed to initialize Langfuse: {exc}. Tracing disabled.")
else:
    logger.info("Langfuse credentials not supplied. Tracing disabled.")


# --------------------------------------------------------------------------------
# Endpoints
# --------------------------------------------------------------------------------
@app.get("/health")
async def health_check():
    """Health check endpoint for service monitoring, orchestrators, and keep-alive pings."""
    llm_info = get_effective_llm_config()
    return {
        "status": "ok",
        "service": "Stock Prism Backend",
        "agent_configured": is_agent_configured(),
        "llm_provider": llm_info["provider"],
        "llm_model": llm_info["model"],
        "langfuse_enabled": langfuse_client is not None,
    }


def escape_for_custommarkdown(text: str) -> str:
    """
    Escape XML-sensitive characters (& and <) for the GenUI XML stream parser.
    Thesys GenUI SDK uses htmlparser2 with { xmlMode: true, decodeEntities: true }.
    """
    return text.replace("&", "&amp;").replace("<", "&lt;")


def extract_clean_prompt(raw_text: str) -> str:
    """Extract clean user text for agent and title without XML framing."""
    if "<content" in raw_text and "</content>" in raw_text:
        match = re.search(r"<content[^>]*>(.*?)</content>", raw_text, re.DOTALL)
        if match:
            text = match.group(1).strip()
            return (
                text.replace("&amp;", "&")
                .replace("&lt;", "<")
                .replace("&gt;", ">")
                .replace("&quot;", '"')
                .replace("&#39;", "'")
            )
    return raw_text


@app.post("/api/chat")
async def chat(request: RequestObject, x_session_token: Optional[str] = Header(None)):
    thread_id = request.threadId or "default_thread"

    # Validate or compute session hash
    if x_session_token:
        if not HEX_64_REGEX.match(x_session_token):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid 64-character hexadecimal X-Session-Token header.",
            )
        session_hash = hashlib.sha256(x_session_token.encode("utf-8")).hexdigest()
    else:
        # Backward compatibility for legacy tests without X-Session-Token
        session_hash = hashlib.sha256(f"legacy_{thread_id}".encode("utf-8")).hexdigest()

    # Thread concurrency guard
    thread_lock = await get_thread_lock(thread_id)
    if thread_lock.locked():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A prompt is currently being processed for this conversation. Please wait for it to complete.",
        )

    recursion_limit = int(os.getenv("AGENT_RECURSION_LIMIT", "20"))
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": recursion_limit,
    }

    # Record user message and initialize assistant placeholder
    repo = StorageRepository(db_manager)
    try:
        raw_prompt = request.prompt.content if hasattr(request.prompt, "content") else str(request.prompt)
        clean_prompt = extract_clean_prompt(raw_prompt)

        # Check / create thread if it does not exist
        existing_thread = await repo.get_thread(thread_id, session_hash)
        if not existing_thread:
            title = (clean_prompt[:45] + "...") if len(clean_prompt) > 45 else clean_prompt
            await repo.create_thread(thread_id, session_hash, title or "New Conversation")

        prompt_id = getattr(request.prompt, "id", None) or f"msg_{uuid.uuid4()}"
        await repo.create_message(
            message_id=prompt_id,
            thread_id=thread_id,
            role="user",
            content=raw_prompt,
            status="completed",
        )

        asst_msg_id = request.responseId or f"resp_{uuid.uuid4()}"
        await repo.create_message(
            message_id=asst_msg_id,
            thread_id=thread_id,
            role="assistant",
            content="",
            status="streaming",
        )
    except Exception as e:
        logger.warning(f"Could not persist pre-chat message record: {e}")
        asst_msg_id = request.responseId or f"resp_{uuid.uuid4()}"

    async def generate():
        # Acquire per-thread lock for the stream's duration
        await thread_lock.acquire()

        # Check if agent is configured with a valid API key
        if not is_agent_configured():
            unconfigured_msg = (
                "<custommarkdown>\n\n⚠️ **AI Model Not Configured**\n\n"
                "Please configure a free API key in your `.env` file to enable analysis:\n"
                "- **Groq (100% Free, Recommended):** Set `GROQ_API_KEY=gsk_...` in `.env` (Get from https://console.groq.com/)\n"
                "- **Google AI Studio (100% Free):** Set `GEMINI_API_KEY=AIzaSy...` in `.env` (Get from https://aistudio.google.com/)\n"
                "- **OpenAI / Custom:** Set `OPENAI_API_KEY=...` in `.env`\n\n</custommarkdown>"
            )
            try:
                await repo.update_message(asst_msg_id, unconfigured_msg, "completed")
            except Exception:
                pass
            finally:
                thread_lock.release()
                await release_thread_lock_if_empty(thread_id)

            yield unconfigured_msg
            return

        span = None
        generation = None
        custom_markdown_opened = False
        full_response = ""
        msg_status = "completed"
        GraphRecursionError = _UnloadedError
        RateLimitError = _UnloadedError

        try:
            HumanMessage, AIMessageChunk, GraphRecursionError, RateLimitError = await _ensure_chat_runtime()
            prompt_text = request.prompt.content if hasattr(request.prompt, "content") else str(request.prompt)
            if langfuse_client:
                span = langfuse_client.start_observation(
                    as_type="span",
                    name="chat-request",
                    input=prompt_text,
                    metadata={"user_id": thread_id},
                )
                generation = langfuse_client.start_observation(
                    as_type="generation",
                    name="agent-stream",
                    model=os.getenv("LLM_MODEL", "agentic-workflow"),
                    input=prompt_text,
                )

            # Emit opening custommarkdown tag for GenUI XML parser
            yield "<custommarkdown>"
            custom_markdown_opened = True

            async for token, _ in agent.astream(
                {
                    "messages": [
                        HumanMessage(content=clean_prompt),
                    ]
                },
                stream_mode="messages",
                config=config,
            ):
                if not isinstance(token, AIMessageChunk) and getattr(token, "type", "") not in ("ai", "AIMessageChunk"):
                    continue

                content = token.content
                if isinstance(content, str) and content:
                    full_response += content
                    yield escape_for_custommarkdown(content)
                elif isinstance(content, list):
                    for part in content:
                        if isinstance(part, str):
                            full_response += part
                            yield escape_for_custommarkdown(part)
                        elif isinstance(part, dict) and "text" in part:
                            text_piece = part["text"]
                            full_response += text_piece
                            yield escape_for_custommarkdown(text_piece)

            if not full_response:
                fallback = "The requested data has been processed, but no additional commentary was generated. Please ask a specific question if you need more details."
                full_response = fallback
                yield fallback

            yield "</custommarkdown>"
            custom_markdown_opened = False

            if generation:
                generation.end(output=full_response)
            if span:
                span.end(output="Request completed successfully")

        except asyncio.CancelledError:
            msg_status = "interrupted"
            logger.warning(f"Client disconnected during generation for thread {thread_id}")
            if custom_markdown_opened and not full_response.endswith("</custommarkdown>"):
                full_response += "\n\n*(Analysis stopped)*</custommarkdown>"
            raise

        except GraphRecursionError as e:
            msg_status = "error"
            logger.warning(f"Agent reached recursion limit ({recursion_limit}): {e}")
            if generation:
                generation.end(status_message=str(e), level="WARNING")
            if span:
                span.end(status_message=str(e), level="WARNING")
            if not custom_markdown_opened:
                yield "<custommarkdown>"
            err_msg = (
                "\n\n⚠️ **Analysis Limit Reached:** "
                "The analysis completed its maximum allowable retrieval steps to protect responsiveness. "
                "Please query a more specific metric or topic."
            )
            full_response += err_msg
            yield err_msg
            yield "</custommarkdown>"

        except RateLimitError as e:
            msg_status = "error"
            headers = getattr(getattr(e, "response", None), "headers", {}) or {}
            retry_after = headers.get("retry-after") or headers.get("Retry-After")
            req_id = headers.get("x-request-id") or headers.get("request-id")
            err_msg = getattr(e, "message", None) or str(e) or ""
            err_lower = err_msg.lower()

            rem_tokens = headers.get("x-ratelimit-remaining-tokens")
            rem_requests = headers.get("x-ratelimit-remaining-requests")

            if "token" in err_lower or "tpm" in err_lower or rem_tokens == "0":
                limit_desc = "token quota (TPM)"
            elif "requests per day" in err_lower or "rpd" in err_lower or rem_requests == "0":
                limit_desc = "daily request quota (RPD)"
            elif "requests per minute" in err_lower or "rpm" in err_lower:
                limit_desc = "requests-per-minute quota (RPM)"
            else:
                limit_desc = "rate limit"

            log_detail = f" [{limit_desc}]" if limit_desc != "rate limit" else ""
            retry_log = f" | Retry-After: {retry_after}s" if retry_after else ""
            req_log = f" | Request ID: {req_id}" if req_id else ""
            logger.warning(
                f"Rate Limit (429){log_detail}{req_log}{retry_log} | Detail: {err_msg}"
            )

            if generation:
                generation.end(status_message=err_msg, level="ERROR")
            if span:
                span.end(status_message=err_msg, level="ERROR")

            wait_str = (
                f" Please wait {retry_after} seconds before trying again."
                if retry_after
                else " Please wait a few moments before trying again."
            )
            req_str = f"\n(Request ID: `{req_id}`)" if req_id and req_id != "N/A" else ""

            if not custom_markdown_opened:
                yield "<custommarkdown>"

            rate_msg = f"\n\n⚠️ **Rate Limit Exceeded (429):** Provider {limit_desc} reached.{wait_str}{req_str}"
            full_response += rate_msg
            yield rate_msg
            yield "</custommarkdown>"

        except Exception as e:
            msg_status = "error"
            logger.error(f"Error during chat generation: {e}")
            if generation:
                generation.end(status_message=str(e), level="ERROR")
            if span:
                span.end(status_message=str(e), level="ERROR")

            if not custom_markdown_opened:
                yield "<custommarkdown>"

            err_str = str(e)
            if "404" in err_str:
                out_err = (
                    f"\n\n⚠️ **Model Error (404):** The model is unavailable or does not exist.\n"
                    f"Please check your `GROQ_MODEL` setting in `.env` (Default: `openai/gpt-oss-120b`).\n"
                    f"Details: {err_str}"
                )
            elif "401" in err_str:
                out_err = "\n\n⚠️ **Authentication Error (401):** Your API key was rejected. Please verify the key in your `.env` file."
            elif "429" in err_str:
                out_err = "\n\n⚠️ **Rate Limit Exceeded (429):** Provider rate limit reached. Please wait a few moments before trying again."
            else:
                out_err = f"\n\n[Error encountered while generating analysis: {escape_for_custommarkdown(err_str)}]"

            full_response += out_err
            yield out_err
            yield "</custommarkdown>"

        finally:
            # Shielded state persistence
            async def _finalize():
                try:
                    final_content = full_response
                    if not final_content.startswith("<custommarkdown>"):
                        final_content = f"<custommarkdown>{final_content}"
                    if not final_content.endswith("</custommarkdown>"):
                        final_content = f"{final_content}</custommarkdown>"

                    await repo.update_message(asst_msg_id, final_content, msg_status)
                    await repo.touch_thread(thread_id)
                except Exception as save_err:
                    logger.warning(f"Could not finalize message record {asst_msg_id}: {save_err}")
                finally:
                    if thread_lock.locked():
                        thread_lock.release()
                    await release_thread_lock_if_empty(thread_id)

            await asyncio.shield(_finalize())

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    logger.info(f"App Initiating on port {port}")
    uvicorn.run(app, host="0.0.0.0", port=port)
