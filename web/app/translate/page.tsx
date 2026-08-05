"use client";

import React, { useState, useEffect, useCallback } from 'react';
import { Languages, Settings2, Share2, Check, ArrowRightLeft } from 'lucide-react';
import Link from 'next/link';
import { motion } from 'framer-motion';
import { SUPPORTED_LANGUAGES } from '../config';
import LanguageDropdown from '../components/LanguageDropdown';
import { useTranslation } from '../lib/i18n';

export default function RoverTranslate() {
  const [activeUrl, setActiveUrl] = useState('');
  const [originalUrl, setOriginalUrl] = useState('');
  
  // Yükleme durumu
  const [isLoaded, setIsLoaded] = useState(false);
  const [view, setView] = useState<'Translated' | 'Original' | 'Both'>('Translated');
  
  // Dil Seçenekleri (İsim olarak tutulur, tıpkı Widget gibi)
  const [sourceLang, setSourceLang] = useState('auto');
  const [targetLang, setTargetLang] = useState('Turkish');
  
  // Hız Seçenekleri
  const [speed, setSpeed] = useState<'Fast' | 'Standard' | 'Best'>('Standard');
  
  const { t } = useTranslation();

  // Sayfa açıldığında tarayıcı diline göre ayarla
  useEffect(() => {
      try {
          const userRawLang = localStorage.getItem('rover_settings');
          let selectedLang = 'tr';
          if (userRawLang) {
              const parsed = JSON.parse(userRawLang);
              selectedLang = parsed.language || navigator.language.split('-')[0] || 'tr';
          } else {
              selectedLang = navigator.language.split('-')[0] || 'tr';
          }
          const found = SUPPORTED_LANGUAGES.find(l => l.code === selectedLang);
          if (found) {
              setTargetLang(found.name);
          } else {
              setTargetLang('English');
          }
      } catch { }
  }, []);

  const generateTranslateUrl = useCallback((url: string, slName: string, tlName: string, currentSpeed: string) => {
    let sl = 'auto';
    if (slName !== 'auto') {
       sl = SUPPORTED_LANGUAGES.find(l => l.name === slName)?.code || 'auto';
    }
    const tl = SUPPORTED_LANGUAGES.find(l => l.name === tlName)?.code || 'en';
    const sep = url.includes('?') ? '&' : '?';
    const finalUrl = `${url}${sep}rover_translate=1&rover_sl=${encodeURIComponent(sl)}&rover_tl=${encodeURIComponent(tl)}&rover_speed=${encodeURIComponent(currentSpeed)}`;
    return `/~/sj/default/${finalUrl}`;
  }, []);

  const applyTranslation = () => {
    if (!originalUrl) return;
    setIsLoaded(true);
    setActiveUrl(generateTranslateUrl(originalUrl, sourceLang, targetLang, speed));
  };

  const initializedRef = React.useRef(false);


  useEffect(() => {
    if (initializedRef.current) return;
    initializedRef.current = true;

    const params = new URLSearchParams(window.location.search);
    let targetUrl = params.get('url');

    if (targetUrl) {
      if (!/^https?:\/\//i.test(targetUrl)) {
        targetUrl = 'https://' + targetUrl;
      }
      setOriginalUrl(targetUrl);

      const initProxy = () => {
        if ('serviceWorker' in navigator && navigator.serviceWorker.controller) {
          try {
            const origin = new URL(targetUrl as string).origin;
            navigator.serviceWorker.controller.postMessage({ type: 'SET_MAIN_ORIGIN', origin });
          } catch {}
        }
        
        
        setActiveUrl(generateTranslateUrl(targetUrl as string, sourceLang, targetLang, speed));

        const messageListener = (event: MessageEvent) => {
          if (event.data && event.data.type === 'PROXY_PROGRESS') {
            if (event.data.step === 5) {
              setIsLoaded(true);
            }
          }
        };

        if ('serviceWorker' in navigator) {
          navigator.serviceWorker.addEventListener('message', messageListener);
        }
        
        setIsLoaded(true);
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
            setTimeout(() => {
              if (!triggered) { 
                triggered = true; 
                initProxy(); 
              }
            }, 500);
          }
        }).catch((err) => {
          console.error('SW registration failed', err);
          initProxy();
        });
      } else {
        initProxy();
      }

    } else {
      setIsLoaded(true);
    }
  }, [generateTranslateUrl, sourceLang, targetLang, speed]);

  return (
    <div style={{ 
      width: '100vw', 
      height: '100vh', 
      margin: 0, 
      padding: '0', 
      backgroundColor: '#1e1e20', // Dark translation header bg
      boxSizing: 'border-box',
      display: 'flex',
      flexDirection: 'column',
      fontFamily: 'system-ui, -apple-system, sans-serif'
    }}>
      <header style={{ 
        display: 'flex', 
        justifyContent: 'space-between', 
        alignItems: 'center', 
        padding: '8px 16px',
        backgroundColor: '#1e1e20',
        color: 'white',
        height: '60px',
        boxSizing: 'border-box',
        borderBottom: '1px solid rgba(255,255,255,0.1)'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
          <Link href="/" className="flex items-center gap-2 text-white no-underline mr-2">
            <span style={{ fontSize: '1.2rem', fontWeight: '800', letterSpacing: '-0.5px' }}>Rover</span>
            <Languages size={20} className="text-blue-400" />
          </Link>

          {/* DİL SEÇİM MENÜSÜ */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', backgroundColor: 'rgba(255,255,255,0.05)', borderRadius: '12px', padding: '4px' }}>
            <LanguageDropdown
              selected={sourceLang === 'auto' ? t("detect_language") : sourceLang}
              onSelect={setSourceLang}
              isSource={true}
            />

            <button onClick={() => {
              if(sourceLang !== 'auto') {
                const temp = sourceLang;
                setSourceLang(targetLang);
                setTargetLang(temp);
              }
            }} style={{ background: 'none', border: 'none', color: '#a1a1aa', cursor: 'pointer', padding: '4px' }}>
              <ArrowRightLeft size={14} />
            </button>

            <LanguageDropdown
              selected={targetLang}
              onSelect={setTargetLang}
              isSource={false}
            />

            <button 
              onClick={applyTranslation}
              style={{
                marginLeft: '8px',
                background: '#3b82f6',
                border: 'none',
                color: 'white',
                borderRadius: '8px',
                padding: '6px 14px',
                fontSize: '0.8rem',
                fontWeight: '600',
                cursor: 'pointer',
                transition: 'background 0.2s'
              }}
              onMouseOver={(e) => e.currentTarget.style.background = '#2563eb'}
              onMouseOut={(e) => e.currentTarget.style.background = '#3b82f6'}
            >
              Translate
            </button>
          </div>

          <div style={{ width: '1px', height: '24px', backgroundColor: 'rgba(255,255,255,0.1)', marginLeft: '8px', marginRight: '8px' }}></div>

          <div style={{ display: 'flex', alignItems: 'center', backgroundColor: 'rgba(255,255,255,0.05)', borderRadius: '12px', padding: '2px', marginRight: '12px' }}>
            {['Fast', 'Standard', 'Best'].map(v => (
              <button 
                key={v}
                onClick={() => setSpeed(v as 'Fast' | 'Standard' | 'Best')}
                style={{
                  padding: '4px 12px',
                  border: 'none',
                  background: speed === v ? 'rgba(255,255,255,0.1)' : 'transparent',
                  color: speed === v ? 'white' : '#a1a1aa',
                  borderRadius: '10px',
                  fontSize: '0.85rem',
                  fontWeight: speed === v ? '600' : '400',
                  cursor: 'pointer',
                  transition: 'all 0.2s'
                }}
              >
                {t(`translate_${v.toLowerCase()}`) !== `translate_${v.toLowerCase()}` ? t(`translate_${v.toLowerCase()}`) : v}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', backgroundColor: 'rgba(255,255,255,0.05)', borderRadius: '12px', padding: '2px' }}>
            {['Translated', 'Original', 'Both'].map(v => (
              <button 
                key={v}
                onClick={() => setView(v as 'Translated' | 'Original' | 'Both')}
                style={{
                  padding: '4px 12px',
                  border: 'none',
                  background: view === v ? 'rgba(255,255,255,0.1)' : 'transparent',
                  color: view === v ? 'white' : '#a1a1aa',
                  borderRadius: '10px',
                  fontSize: '0.85rem',
                  fontWeight: view === v ? '600' : '400',
                  cursor: 'pointer',
                  transition: 'all 0.2s'
                }}
              >
                {v}
              </button>
            ))}
          </div>

        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <div style={{ 
            display: 'flex', 
            alignItems: 'center', 
            gap: '8px',
            backgroundColor: 'rgba(255,255,255,0.05)',
            border: '1px solid rgba(255,255,255,0.1)',
            borderRadius: '20px',
            padding: '4px 16px',
            fontSize: '0.75rem',
            color: '#a1a1aa',
            maxWidth: '200px',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap'
          }}>
            {originalUrl}
          </div>
          <div style={{ 
            width: '28px', 
            height: '28px', 
            borderRadius: '50%', 
            display: 'flex', 
            alignItems: 'center', 
            justifyContent: 'center',
            backgroundColor: isLoaded ? 'rgba(59, 130, 246, 0.1)' : 'rgba(255,255,255,0.05)',
            color: isLoaded ? '#3b82f6' : '#a1a1aa'
          }}>
            {isLoaded ? <Check size={16} /> : <motion.div animate={{ rotate: 360 }} transition={{ repeat: Infinity, duration: 1, ease: "linear" }}><Settings2 size={16} /></motion.div>}
          </div>
          <button style={{ 
            background: 'none', 
            border: 'none', 
            color: '#a1a1aa', 
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '4px'
          }}>
            <Share2 size={18} />
          </button>
        </div>
      </header>

      <div style={{ 
        flex: 1, 
        backgroundColor: '#171717',
        position: 'relative',
        display: 'flex'
      }}>
        {view === 'Both' ? (
          <>
            <div style={{ flex: 1, borderRight: '1px solid rgba(255,255,255,0.1)' }}>
              {activeUrl ? (
                <iframe src={`/~/sj/default/${originalUrl}`} style={{ width: '100%', height: '100%', border: 'none', backgroundColor: '#fff' }} title="Original"></iframe>
              ) : null}
            </div>
            <div style={{ flex: 1 }}>
              {activeUrl ? (
                <iframe src={activeUrl} style={{ width: '100%', height: '100%', border: 'none', backgroundColor: '#fff' }} title="Translated"></iframe>
              ) : null}
            </div>
          </>
        ) : (
          activeUrl ? (
            <iframe 
              src={view === 'Original' ? `/~/sj/default/${originalUrl}` : activeUrl} 
              style={{ width: '100%', height: '100%', border: 'none', display: 'block', backgroundColor: '#fff' }}
              title="Translation View"
              sandbox="allow-same-origin allow-scripts allow-forms allow-popups allow-modals"
            ></iframe>
          ) : <div style={{ width: '100%', height: '100%', backgroundColor: '#171717' }}></div>
        )}


      </div>
    </div>
  );
}
