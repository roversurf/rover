import { NextRequest, NextResponse } from "next/server";

export async function GET(req: NextRequest) {
  const { searchParams } = new URL(req.url);
  const targetUrl = searchParams.get("url");

  if (!targetUrl) {
    return NextResponse.json({ error: "No URL provided" }, { status: 400 });
  }

  try {
    let validUrl = targetUrl;
    if (!validUrl.startsWith("http://") && !validUrl.startsWith("https://")) {
      validUrl = "https://" + validUrl;
    }
    const urlObj = new URL(validUrl);
    const hostname = urlObj.hostname.replace(/^www\./, "");
    
    // Default fallback values
    let date = "Data unavailable";
    let speed = "Average";
    let language = "English";
    let adsCount = "Scan required";
    const https = validUrl.startsWith("https://");

    // 1. Fetch REAL Domain Registration Date via RDAP (WHOIS REST API)
    try {
      // Get the TLD (e.g., com, org, net)
      const parts = hostname.split('.');
      if (parts.length >= 2) {
        const rdapRes = await fetch(`https://rdap.org/domain/${hostname}`, { 
            headers: { "Accept": "application/rdap+json" },
            next: { revalidate: 86400 } // cache for 1 day
        });
        if (rdapRes.ok) {
          const rdapData = await rdapRes.json();
          interface RdapEvent { eventAction: string; eventDate?: string; }
          const registrationEvent = rdapData.events?.find((e: RdapEvent) => e.eventAction === "registration");
          if (registrationEvent && registrationEvent.eventDate) {
            date = registrationEvent.eventDate.split('T')[0]; // Extract YYYY-MM-DD
          }
        }
      }
    } catch {
      console.error("RDAP fetch failed for", hostname);
    }

    // 2. Fetch the actual website to measure REAL speed and REAL language
    try {
      const startTime = Date.now();
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 2500);
      
      const siteRes = await fetch(validUrl, { 
          method: 'GET',
          headers: {
              "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
          },
          signal: controller.signal
      });
      clearTimeout(timeoutId);
      const endTime = Date.now();
      const duration = endTime - startTime;

      if (duration < 500) speed = "Very Fast";
      else if (duration < 1200) speed = "Fast";
      else if (duration < 2500) speed = "Average";
      else speed = "Slow";

      // Detect Real Language from HTML lang attribute
      const htmlText = await siteRes.text();
      const langMatch = htmlText.match(/<html[^>]*lang=["']([^"']+)["']/i);
      
      const langNames: Record<string, string> = {
          "en": "English", "tr": "Turkish", "es": "Spanish", "fr": "French", 
          "de": "German", "ru": "Russian", "zh": "Chinese", "ja": "Japanese",
          "it": "Italian", "ar": "Arabic", "pt": "Portuguese", "ko": "Korean"
      };

      if (langMatch && langMatch[1]) {
          const code = langMatch[1].split('-')[0].toLowerCase();
          language = langNames[code] || langMatch[1].toUpperCase();
      }

      // Basic Tracker Detection by searching HTML for common ad/analytics scripts
      let trackers = 0;
      if (htmlText.includes("google-analytics.com")) trackers++;
      if (htmlText.includes("googletagmanager.com")) trackers++;
      if (htmlText.includes("connect.facebook.net")) trackers++;
      if (htmlText.includes("hotjar.com")) trackers++;
      if (htmlText.includes("ads.twitter.com")) trackers++;
      if (htmlText.includes("doubleclick.net")) trackers++;
      if (htmlText.includes("amazon-adsystem.com")) trackers++;
      
      if (trackers === 0) {
          adsCount = "None detected";
      } else {
          adsCount = `${trackers} active trackers`;
      }

    } catch {
      speed = "Slow (Timeout)";
    }

    return NextResponse.json({
      date,
      speed,
      language,
      ads: adsCount,
      https
    });

  } catch {
    return NextResponse.json({ error: "Failed to analyze site" }, { status: 500 });
  }
}
