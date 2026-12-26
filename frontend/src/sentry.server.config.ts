import * as Sentry from "@sentry/nextjs";

const environment =
  process.env.SENTRY_ENVIRONMENT ||
  process.env.NODE_ENV ||
  "development";
const isProduction = environment === "production";

Sentry.init({
  dsn: process.env.SENTRY_DSN || process.env.NEXT_PUBLIC_SENTRY_DSN,
  environment,
  release: process.env.SENTRY_RELEASE || undefined,
  // Capture 100% of traces outside production; start at 10% in production.
  tracesSampleRate: isProduction ? 0.1 : 1.0,
  integrations: [
    Sentry.consoleLoggingIntegration({
      levels: ["log", "info", "warn", "error"],
    }),
  ],
});
