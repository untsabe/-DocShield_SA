import fs from 'node:fs'
import https from 'node:https'
import path from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig, type ProxyOptions } from 'vite'

// Local HTTPS certificates created by backend/tools/make_dev_certs.py
const certDir = path.resolve(import.meta.dirname, '../backend/certs')
const read = (f: string) => fs.readFileSync(path.join(certDir, f))
const haveCerts = fs.existsSync(path.join(certDir, 'localhost.pem'))
const apiTarget = process.env.VERIGUARD_API ?? (haveCerts ? 'https://127.0.0.1:8443' : 'http://127.0.0.1:8000')

const apiProxy: Record<string, ProxyOptions> = {
  '/api': {
    target: apiTarget,
    // Verify the API's certificate against the local CA: a forged certificate
    // (man-in-the-middle) makes the proxy refuse to connect.
    secure: true,
    agent: haveCerts ? new https.Agent({ ca: read('dev-ca.pem'), minVersion: 'TLSv1.2' }) : undefined,
    // Keep the browser's Host header so the API's allowed-host check still applies.
    changeOrigin: false,
  },
}

// Same rules as deploy/Caddyfile, so problems show up before production.
export const CSP = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self' https://fonts.googleapis.com",
  "font-src 'self' https://fonts.gstatic.com",
  "img-src 'self' blob: data:",
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'none'",
  "form-action 'self'",
  "frame-ancestors 'none'",
  'upgrade-insecure-requests',
].join('; ')

const baseHeaders = {
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=(), usb=()',
  'Cross-Origin-Opener-Policy': 'same-origin',
  // Never HSTS on localhost (it would force HTTPS on every local project); max-age=0 clears an old rule.
  ...(haveCerts ? { 'Strict-Transport-Security': 'max-age=0' } : {}),
}

const httpsOptions = haveCerts ? { key: read('localhost-key.pem'), cert: read('localhost.pem') } : undefined

export default defineConfig({
  plugins: [react()],
  build: { sourcemap: false }, // don't publish the original source
  server: {
    host: 'localhost',
    port: 5180,
    strictPort: true,
    https: httpsOptions,
    proxy: apiProxy,
    // The dev server needs inline scripts for hot reload, so the strict CSP applies to preview/production only.
    headers: baseHeaders,
  },
  preview: {
    host: 'localhost',
    port: 4180,
    https: httpsOptions,
    proxy: apiProxy,
    headers: { ...baseHeaders, 'Content-Security-Policy': CSP },
  },
})
