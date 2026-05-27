"use client";

import React, { useState, useEffect } from 'react';
import { ExternalLink, Globe, Cpu, Server } from 'lucide-react';

export default function RoverProxy() {
  const [activeUrl, setActiveUrl] = useState('');
  const [originalUrl, setOriginalUrl] = useState('');
  const [siteName, setSiteName] = useState('');
  
  // Yükleme durumu
  const [loadingStep, setLoadingStep] = useState(0);
  const [progress, setProgress] = useState(0);
  const [isLoaded, setIsLoaded] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    let targetUrl = params.get('url');

    if (targetUrl) {
      if (!/^https?:\/\//i.test(targetUrl)) {
        targetUrl = 'https://' + targetUrl;
      }
      
      setOriginalUrl(targetUrl);
      
      try {
        const domain = new URL(targetUrl).hostname.replace(/^www\./, '');
        setSiteName(domain);
      } catch (e) {
        setSiteName(targetUrl);
      }

      const initProxy = () => {
        if ('serviceWorker' in navigator && navigator.serviceWorker.controller) {
          try {
            const origin = new URL(targetUrl as string).origin;
            navigator.serviceWorker.controller.postMessage({ type: 'SET_MAIN_ORIGIN', origin });
          } catch (e) {}
        }
        
        setActiveUrl(`/~/sj/default/${targetUrl}`);
        
        // Step 1: Proxy initialization
        setLoadingStep(1);
        setProgress(20);

        const messageListener = (event: MessageEvent) => {
          if (event.data && event.data.type === 'PROXY_PROGRESS') {
            setLoadingStep(event.data.step);
            setProgress(event.data.prog);
            if (event.data.step === 5) {
              setTimeout(() => setIsLoaded(true), 300);
            }
          }
        };

        if ('serviceWorker' in navigator) {
          navigator.serviceWorker.addEventListener('message', messageListener);
        }
      };

      if ('serviceWorker' in navigator) {
        navigator.serviceWorker.register('/sw.js').then(() => {
          if (navigator.serviceWorker.controller) {
            initProxy();
          } else {
            let triggered = false;
            navigator.serviceWorker.addEventListener('controllerchange', () => {
              if (!triggered) { 
                triggered = true; 
                initProxy(); 
              }
            });
            // Fail-safe: Hard refresh durumunda 'controllerchange' tetiklenmez, bu yüzden 500ms sonra zorla başlat
            setTimeout(() => {
              if (!triggered) { 
                triggered = true; 
                initProxy(); 
              }
            }, 500);
          }
        }).catch((err) => {
          console.error('SW registration failed', err);
          initProxy(); // Fail-safe
        });
      } else {
        initProxy();
      }

    } else {
      setIsLoaded(true);
    }
  }, []);

  return (
    <div style={{ 
      width: '100vw', 
      height: '100vh', 
      margin: 0, 
      padding: '0 8px 8px 8px', 
      backgroundColor: '#3b82f6', // Rover Mavi Çerçeve
      boxSizing: 'border-box',
      display: 'flex',
      flexDirection: 'column',
      fontFamily: 'system-ui, -apple-system, sans-serif'
    }}>
      <header style={{ 
        display: 'flex', 
        justifyContent: 'space-between', 
        alignItems: 'center', 
        padding: '16px 8px',
        backgroundColor: '#3b82f6', // Rover Mavi
        color: 'white',
        height: '64px',
        boxSizing: 'border-box'
      }}>
        <div style={{ fontSize: '1.2rem', display: 'flex', alignItems: 'center', gap: '8px', fontWeight: '600', letterSpacing: '0.5px' }}>
          <span>{siteName}</span>
        </div>

        {originalUrl && (
          <a 
            href={originalUrl} 
            target="_blank" 
            rel="noopener noreferrer"
            style={{ 
              display: 'flex', 
              alignItems: 'center', 
              gap: '8px', 
              color: 'white', 
              textDecoration: 'none',
              fontSize: '0.95rem',
              fontWeight: '500',
              backgroundColor: 'rgba(255, 255, 255, 0.15)',
              padding: '8px 16px',
              borderRadius: '8px',
              border: '1px solid rgba(255, 255, 255, 0.3)',
              transition: 'all 0.2s ease',
              cursor: 'pointer'
            }}
            onMouseOver={(e) => {
              e.currentTarget.style.backgroundColor = 'rgba(255, 255, 255, 0.25)';
            }}
            onMouseOut={(e) => {
              e.currentTarget.style.backgroundColor = 'rgba(255, 255, 255, 0.15)';
            }}
          >
            <span>Visit original site</span>
            <ExternalLink size={18} />
          </a>
        )}
      </header>

      <div style={{ 
        flex: 1, 
        backgroundColor: '#171717', // Siyah Arkaplan
        borderRadius: '8px',
        overflow: 'hidden',
        boxShadow: '0 4px 6px -1px rgba(0, 0, 0, 0.2)',
        position: 'relative'
      }}>
        {activeUrl ? (
          <iframe 
            src={activeUrl} 
            style={{ width: '100%', height: '100%', border: 'none', display: 'block', backgroundColor: '#fff' }}
            title="Rover Proxy View"
            sandbox="allow-same-origin allow-scripts allow-forms allow-popups allow-modals"
          ></iframe>
        ) : (
          <div style={{ width: '100%', height: '100%', backgroundColor: '#171717' }}></div>
        )}

        {!isLoaded && (
          <div style={{
            position: 'absolute',
            inset: 0,
            backgroundColor: '#171717', 
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            color: '#a3a3a3',
            fontFamily: 'monospace',
            padding: '24px',
            zIndex: 10
          }}>
            <div style={{ width: '100%', maxWidth: '480px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '32px', color: 'white' }}>
                <h2 style={{ fontSize: '1.5rem', fontWeight: '500', margin: 0 }}>Establishing Secure Connection</h2>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '16px', marginBottom: '40px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '12px', opacity: loadingStep >= 1 ? 1 : 0.3 }}>
                  <Globe size={18} color={loadingStep >= 1 ? '#3b82f6' : 'currentColor'} />
                  <span style={{ width: '100px' }}>DNS:</span>
                  <span style={{ color: loadingStep >= 1 ? 'white' : 'currentColor' }}>{loadingStep >= 1 ? 'Resolved via encrypted proxy' : 'Resolving...'}</span>
                </div>
                
                <div style={{ display: 'flex', alignItems: 'center', gap: '12px', opacity: loadingStep >= 2 ? 1 : 0.3 }}>
                  <Server size={18} color={loadingStep >= 2 ? '#3b82f6' : 'currentColor'} />
                  <span style={{ width: '100px' }}>IP Address:</span>
                  <span style={{ color: loadingStep >= 2 ? 'white' : 'currentColor' }}>{loadingStep >= 2 ? 'Masked (Anonymous Node)' : 'Fetching...'}</span>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '12px', opacity: loadingStep >= 3 ? 1 : 0.3 }}>
                  <ExternalLink size={18} color={loadingStep >= 3 ? '#3b82f6' : 'currentColor'} />
                  <span style={{ width: '100px' }}>Location:</span>
                  <span style={{ color: loadingStep >= 3 ? 'white' : 'currentColor' }}>{loadingStep >= 3 ? 'Routing via secure relays' : 'Locating...'}</span>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '12px', opacity: loadingStep >= 4 ? 1 : 0.3 }}>
                  <Cpu size={18} color={loadingStep >= 4 ? '#3b82f6' : 'currentColor'} />
                  <span style={{ width: '100px' }}>User Agent:</span>
                  <span style={{ color: loadingStep >= 4 ? 'white' : 'currentColor' }}>{loadingStep >= 4 ? 'Spoofed & Protected' : 'Initializing...'}</span>
                </div>
              </div>

              <div style={{ width: '100%', height: '4px', backgroundColor: 'rgba(255,255,255,0.1)', borderRadius: '4px', overflow: 'hidden' }}>
                <div style={{ 
                  width: `${progress}%`, 
                  height: '100%', 
                  backgroundColor: '#3b82f6', 
                  transition: 'width 0.4s ease-out' 
                }} />
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
