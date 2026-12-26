import * as Sentry from "@sentry/nextjs";

const environment =
  process.env.NEXT_PUBLIC_SENTRY_ENVIRONMENT ||
  process.env.NODE_ENV ||
  "development";
const isProduction = environment === "production";

Sentry.init({
  dsn: process.env.NEXT_PUBLIC_SENTRY_DSN,
  environment,
  release: process.env.NEXT_PUBLIC_SENTRY_RELEASE || undefined,
  // Capture 100% of traces outside production; start at 10% in production.
  tracesSampleRate: isProduction ? 0.1 : 1.0,
  integrations: [
    // Session Replay: all text, media and inputs stay masked/blocked by default.
    Sentry.replayIntegration({
      maskAllText: true,
      blockAllMedia: true,
      maskAllInputs: true,
    }),
    Sentry.consoleLoggingIntegration({
      levels: ["log", "info", "warn", "error"],
    }),
  ],
  // Record all sessions outside production; in production sample 10% of
  // sessions plus 100% of sessions where an error occurs.
  replaysSessionSampleRate: isProduction ? 0.1 : 1.0,
  replaysOnErrorSampleRate: 1.0,
});

export const onRouterTransitionStart = Sentry.captureRouterTransitionStart;
