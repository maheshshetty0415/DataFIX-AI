import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';

/**
 * Runtime API proxy middleware.
 * Routes browser /api/* requests on the Next.js server to the configured backend
 * (e.g., http://datafix-backend:8000 inside Docker Compose, or http://localhost:8000 locally)
 * without exposing internal container hostnames to the browser.
 */
export function middleware(request: NextRequest) {
  const backendUrl =
    process.env.BACKEND_URL ||
    process.env.NEXT_PUBLIC_BACKEND_URL ||
    (process.env.NODE_ENV === 'development' ? 'http://localhost:8000' : '');

  if (backendUrl && request.nextUrl.pathname.startsWith('/api/')) {
    const cleanBase = backendUrl.replace(/\/+$/, '');
    const targetUrl = new URL(
      `${request.nextUrl.pathname}${request.nextUrl.search}`,
      cleanBase
    );
    return NextResponse.rewrite(targetUrl);
  }

  return NextResponse.next();
}

export const config = {
  matcher: '/api/:path*',
};
