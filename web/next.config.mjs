const hisnApiOrigin = process.env.HISN_API_URL ?? 'http://127.0.0.1:8000'
const hisnEndpoints = ['login', 'query', 'groups', 'upload']

/** @type {import('next').NextConfig} */
const nextConfig = {
  typescript: {
    ignoreBuildErrors: true,
  },
  images: {
    unoptimized: true,
  },
  async rewrites() {
    return hisnEndpoints.map((endpoint) => ({
      source: `/api/hisn/${endpoint}`,
      destination: `${hisnApiOrigin}/${endpoint}`,
    }))
  },
  async headers() {
    return [
      {
        source: '/:path*',
        headers: [
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
          { key: 'X-Frame-Options', value: 'SAMEORIGIN' },
          { key: 'Permissions-Policy', value: 'camera=(), microphone=(), geolocation=()' },
        ],
      },
    ]
  },
}

export default nextConfig
