import { getRequestConfig } from "next-intl/server";
import { cookies, headers } from "next/headers";
import { LOCALE_COOKIE, locales, type Locale } from "./config";

export default getRequestConfig(async () => {
  const c = (await cookies()).get(LOCALE_COOKIE)?.value as Locale | undefined;
  const path = (await headers()).get("x-dk-path") || "/";
  const isMerchant = path === "/m" || path.startsWith("/m/") || path.startsWith("/soundbox");
  const locale: Locale = c && locales.includes(c) ? c : isMerchant ? "hi" : "en";
  return { locale, messages: (await import(`../messages/${locale}.json`)).default, timeZone: "Asia/Kolkata" };
});
