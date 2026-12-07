/** Public runtime configuration (inlined by Next at build time). */
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8010").replace(/\/+$/, "");
export const DEFAULT_TENANT = process.env.NEXT_PUBLIC_DEFAULT_TENANT || "demo-bank";
export const APP_NAME = "TradeEagle";
