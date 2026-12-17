import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'node:path'
import fs from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import * as esbuild from 'esbuild'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const require = createRequire(import.meta.url)

const DEV_SDK_CACHE_FILE = path.resolve(__dirname, 'node_modules/.vite/genui-sdk-dev.mjs')
const SDK_ENTRY_FILE = path.resolve(__dirname, 'node_modules/@thesysai/genui-sdk/dist/index.js')
const REACT_SINGLETONS: Record<string, string> = {
  'react': '__PRISM_NS_REACT__',
  'react-dom': '__PRISM_NS_REACT_DOM__',
  'react-dom/client': '__PRISM_NS_REACT_DOM_CLIENT__',
  'react/jsx-runtime': '__PRISM_NS_REACT_JSX__',
  'react/jsx-dev-runtime': '__PRISM_NS_REACT_JSX_DEV__',
}

/**
 * Ensures @thesysai/genui-sdk is pre-bundled into a single ESM file in dev mode
 * while sharing Vite's pre-bundled React singletons via top-level imports.
 * Prevents Vite's esbuild splitter from emitting 2,000+ micro-chunks on startup.
 */
async function ensureDevGenUISdkBundle(): Promise<void> {
  if (!fs.existsSync(SDK_ENTRY_FILE)) return
  const sdkStat = fs.statSync(SDK_ENTRY_FILE)
  const configStat = fs.statSync(fileURLToPath(import.meta.url))
  const newestSourceMs = Math.max(sdkStat.mtimeMs, configStat.mtimeMs)
  if (fs.existsSync(DEV_SDK_CACHE_FILE)) {
    const cacheStat = fs.statSync(DEV_SDK_CACHE_FILE)
    if (cacheStat.mtimeMs >= newestSourceMs) {
      return
    }
  }

  fs.mkdirSync(path.dirname(DEV_SDK_CACHE_FILE), { recursive: true })
  const bridgePlugin: esbuild.Plugin = {
    name: 'react-singleton-and-css-bridge',
    setup(build) {
      build.onResolve({ filter: /.*/ }, (args) => {
        if (Object.prototype.hasOwnProperty.call(REACT_SINGLETONS, args.path)) {
          return { path: args.path, namespace: 'react-singleton-bridge' }
        }
        if (args.path.endsWith('.css')) {
          const resolved = args.path.startsWith('.')
            ? path.resolve(args.resolveDir, args.path)
            : require.resolve(args.path, { paths: [args.resolveDir] })
          return { path: resolved.replace(/\\/g, '/'), external: true }
        }
        return null
      })
      build.onLoad({ filter: /.*/, namespace: 'react-singleton-bridge' }, (args) => {
        const nsVar = REACT_SINGLETONS[args.path]
        return {
          contents: `const d = (${nsVar}.default && typeof ${nsVar}.default === 'object') ? ${nsVar}.default : ${nsVar}; module.exports = Object.assign({ __esModule: true, default: d }, d, ${nsVar});`,
          loader: 'js',
        }
      })
    },
  }

  const bannerImports = Object.entries(REACT_SINGLETONS)
    .map(([pkg, varName]) => `import * as ${varName} from ${JSON.stringify(pkg)};`)
    .join('\n')

  await esbuild.build({
    entryPoints: ['@thesysai/genui-sdk'],
    bundle: true,
    format: 'esm',
    splitting: false,
    minify: true,
    sourcemap: false,
    define: {
      'process.env.NODE_ENV': '"development"',
    },
    banner: {
      js: bannerImports,
    },
    plugins: [bridgePlugin],
    loader: { '.woff': 'file', '.woff2': 'file', '.ttf': 'file' },
    outfile: DEV_SDK_CACHE_FILE,
    absWorkingDir: __dirname,
  })
}

// https://vite.dev/config/
export default defineConfig(async ({ command }) => {
  const isServe = command === 'serve' && fs.existsSync(SDK_ENTRY_FILE)
  if (isServe) {
    await ensureDevGenUISdkBundle()
  }

  return {
    plugins: [react()],
    resolve: isServe
      ? {
          alias: [
            {
              find: /^@thesysai\/genui-sdk$/,
              replacement: DEV_SDK_CACHE_FILE,
            },
          ],
        }
      : undefined,
    optimizeDeps: {
      exclude: ['@thesysai/genui-sdk'],
      include: ['react', 'react-dom', 'react-dom/client', 'react/jsx-runtime', 'react/jsx-dev-runtime'],
    },
    server: {
      port: 3000,
      proxy: {
        '/api': {
          target: 'http://localhost:8000',
          changeOrigin: true,
        },
      },
    },
  }
})
