import type { MessageResponse } from './chatApi';

/**
 * Thesys C1 GenUI SDK Message structure expected by useThreadManager's loadThread.
 * In @thesysai/genui-sdk (index.d.ts line 11590):
 *
 *   export declare type Message = {
 *       id: string;
 *       role: 'user' | 'assistant';
 *       content?: string;
 *   };
 *
 * The SDK's useThreadManager hook takes the result of loadThread(threadId)
 * and passes it through its internal fromOpenAIMessages mapper:
 * - For assistant messages: assigns templateProps: { content: message.content }
 * - For user messages: parses XML via htmlparser2 looking for <content thesys="true">...
 *
 * If content is missing or is already a Crayon internal message object,
 * fromOpenAIMessages strips the message text, causing a blank chat canvas.
 */
export interface GenUIMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
}

function escapeXml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/**
 * Lossless message converter for Stock Prism & Thesys C1 GenUI SDK.
 * Converts stored database messages into the exact OpenAI-compatible XML-framed
 * representation expected by @thesysai/genui-sdk's loadThread hook.
 */
export function toGenUIMessages(records: MessageResponse[]): GenUIMessage[] {
  return records
    .filter((r) => r.role === 'user' || r.role === 'assistant')
    .map((r): GenUIMessage => {
      if (r.role === 'user') {
        let content = r.content || '';
        // If the user message is not already framed in <content>, frame it
        if (!content.includes('<content')) {
          content = `<content thesys="true">${escapeXml(content)}</content>`;
        }
        // If metadata contains context, append <context> tag if not already present
        if (r.metadata_json && !content.includes('<context>')) {
          try {
            const meta = JSON.parse(r.metadata_json);
            if (meta.context) {
              const ctxStr = typeof meta.context === 'string' ? meta.context : JSON.stringify(meta.context);
              content += `<context>${escapeXml(ctxStr)}</context>`;
            }
          } catch {
            // ignore malformed metadata
          }
        }
        return {
          id: r.id,
          role: 'user',
          content,
        };
      }

      // Assistant message: ensure it is framed in <custommarkdown>
      let content = r.content || '';
      if (content && !content.includes('<custommarkdown>')) {
        content = `<custommarkdown>${content}</custommarkdown>`;
      }
      return {
        id: r.id,
        role: 'assistant',
        content,
      };
    });
}

// Backward-compatible alias
export const toCrayonMessages = toGenUIMessages;
