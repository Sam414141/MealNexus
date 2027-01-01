import { readFileSync } from 'node:fs'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const { MEALNEXUS_LAN_CERT, MEALNEXUS_LAN_KEY, MEALNEXUS_LAN_PROXY } = process.env

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    ...(MEALNEXUS_LAN_PROXY && {
      cors: false,
      proxy: {
        '/api': {
          target: MEALNEXUS_LAN_PROXY,
          configure(proxy) {
            proxy.on('proxyReq', (outgoing, incoming) => {
              // Uvicorn trusts this loopback proxy. Only forward connection data it observed.
              for (const name of Object.keys(incoming.headers)) {
                if (name === 'forwarded' || name.startsWith('x-forwarded-')) {
                  outgoing.removeHeader(name)
                }
              }
              outgoing.setHeader('X-Forwarded-For', incoming.socket.remoteAddress)
              outgoing.setHeader('X-Forwarded-Proto', incoming.socket.encrypted ? 'https' : 'http')
            })
          },
        },
      },
    }),
    ...(MEALNEXUS_LAN_CERT && MEALNEXUS_LAN_KEY && {
      https: {
        cert: readFileSync(MEALNEXUS_LAN_CERT),
        key: readFileSync(MEALNEXUS_LAN_KEY),
      },
    }),
  },
})
