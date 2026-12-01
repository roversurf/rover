"use client";

import React, { useEffect, useRef, useState } from "react";
import mapboxgl from "mapbox-gl";
import "mapbox-gl/dist/mapbox-gl.css";
import { MAPBOX, API } from "../config";
import { motion, AnimatePresence } from "framer-motion";
import { MapPin, Navigation, Layers, Sun, Moon, Sunset, Globe as GlobeIcon, Map as MapIcon, X, Filter, Search } from "lucide-react";
import { clsx } from "clsx";
import { useTranslation } from "../lib/i18n";
import { loadSettings } from "./SettingsModal";

// The map follows the site theme: light theme -> streets, any dark theme (or
// "system" on a dark OS) -> the dark map.
function themeMapStyle(): "streets" | "dark" {
  if (typeof window === "undefined") return "streets";
  const theme = loadSettings().theme || "system";
  if (theme === "light") return "streets";
  if (theme === "system") return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "streets";
  return "dark";
}

mapboxgl.accessToken = MAPBOX.token;

// Custom Mapbox control styles
const mapboxControlStyles = `
  .mapboxgl-ctrl-group {
    background: #202124 !important;
    border: 1px solid rgba(255, 255, 255, 0.1) !important;
    border-radius: 12px !important;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3) !important;
  }
  .mapboxgl-ctrl-group button {
    background-color: transparent !important;
    border: none !important;
    width: 36px !important;
    height: 36px !important;
  }
  .mapboxgl-ctrl-group button:hover {
    background-color: rgba(59, 130, 246, 0.1) !important;
  }
  .mapboxgl-ctrl-group button + button {
    border-top: 1px solid rgba(255, 255, 255, 0.05) !important;
  }
  .mapboxgl-ctrl-icon {
    filter: invert(1) !important;
  }
  .mapboxgl-ctrl-compass {
    filter: invert(1) !important;
  }
`;

// Inject styles
if (typeof document !== 'undefined') {
  const styleId = 'mapbox-custom-styles';
  if (!document.getElementById(styleId)) {
    const style = document.createElement('style');
    style.id = styleId;
    style.textContent = mapboxControlStyles;
    document.head.appendChild(style);
  }
}

interface POIResult {
  id: number;
  name: string;
  category: string;
  coordinates: { lat: number; lng: number };
  address?: string;
  city?: string;
  phone?: string;
  website?: string;
  opening_hours?: string;
  cuisine?: string;
  description?: string;
  image?: string;
  distance?: number;
  kind?: "poi" | "place" | "address";
}

interface MapViewProps {
  query: string;
}

const POI_CATEGORIES = [
  { id: "restaurant", label: "Restaurants" },
  { id: "cafe", label: "Cafes" },
  { id: "hotel", label: "Hotels" },
  { id: "hospital", label: "Hospitals" },
  { id: "pharmacy", label: "Pharmacies" },
  { id: "bank", label: "Banks" },
  { id: "atm", label: "ATMs" },
  { id: "bar", label: "Bars" },
  { id: "fast_food", label: "Fast Food" },
  { id: "fuel", label: "Gas Stations" },
  { id: "parking", label: "Parking" },
  { id: "supermarket", label: "Supermarkets" },
  { id: "cinema", label: "Cinemas" },
  { id: "museum", label: "Museums" },
  { id: "park", label: "Parks" },
];

// Helper function to convert meters to pixels at max zoom
function metersToPixelsAtMaxZoom(meters: number, latitude: number) {
  return meters / 0.075 / Math.cos(latitude * Math.PI / 180);
}

export default function MapView({ query }: MapViewProps) {
  const { t } = useTranslation();
  const mapContainer = useRef<HTMLDivElement>(null);
  const map = useRef<mapboxgl.Map | null>(null);
  const [loading, setLoading] = useState(true);
  const [results, setResults] = useState<POIResult[]>([]);
  const [selectedPOI, setSelectedPOI] = useState<POIResult | null>(null);
  const [center, setCenter] = useState<[number, number]>([28.9784, 41.0082]); // Will be updated with real location
  const [projection, setProjection] = useState<"mercator" | "globe">("mercator");
  const [style, setStyle] = useState("streets");
  const stylePicked = useRef(false); // the user chose a style by hand: stop following the theme
  const [lighting, setLighting] = useState<"day" | "night" | "dawn" | "dusk">("day");
  const [showSatellite, setShowSatellite] = useState(false);
  const [showLabels, setShowLabels] = useState(true);
  const [showPOI, setShowPOI] = useState(true);
  const [selectedCategory, setSelectedCategory] = useState("restaurant");
  const [radius, setRadius] = useState(20000);
  const markers = useRef<mapboxgl.Marker[]>([]);
  const userMarker = useRef<mapboxgl.Marker | null>(null);
  const radiusCircle = useRef<string | null>(null);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [userLocation, setUserLocation] = useState<[number, number] | null>(() => {
    if (typeof window === "undefined") return null;
    try {
      const saved = JSON.parse(localStorage.getItem("rover_last_location") || "null");
      return Array.isArray(saved) && saved.length === 2 ? [Number(saved[0]), Number(saved[1])] : null;
    } catch {
      return null;
    }
  });
  const [showUserLocation, setShowUserLocation] = useState(() => {
    // Read from localStorage
    if (typeof window !== 'undefined') {
      return localStorage.getItem('showUserLocation') === 'true';
    }
    return false;
  });


  // Get user location on mount (with IP fallback) - ALWAYS detect, but only show if showUserLocation is true
  useEffect(() => {
    const detectLocation = async () => {
      const getIPLocation = async () => {
        try {
          console.log("[MapView] Trying IP-based geolocation...");
          const res = await fetch("https://ipapi.co/json/");
          if (res.ok) {
            const data = await res.json();
            const ipLoc: [number, number] = [data.longitude, data.latitude];
            console.log("[MapView] IP location:", ipLoc, data.city, data.country_name);
            setUserLocation(ipLoc);
            setCenter(ipLoc); // Use real location as default
            try { localStorage.setItem("rover_last_location", JSON.stringify(ipLoc)); } catch { }
          }
        } catch (error) {
          console.log("[MapView] IP geolocation failed");
        }
      };

      if (navigator.geolocation) {
        const timeoutId = setTimeout(() => {
          console.log("[MapView] Geolocation timeout, falling back to IP location");
          getIPLocation();
        }, 3000);

        navigator.geolocation.getCurrentPosition(
          (position) => {
            clearTimeout(timeoutId);
            const userLoc: [number, number] = [position.coords.longitude, position.coords.latitude];
            console.log("[MapView] Browser geolocation:", userLoc);
            setUserLocation(userLoc);
            setCenter(userLoc); // Use real location as default
            try { localStorage.setItem("rover_last_location", JSON.stringify(userLoc)); } catch { }
          },
          (error) => {
            clearTimeout(timeoutId);
            console.log("[MapView] Geolocation denied:", error.message);
            getIPLocation();
          },
          { timeout: 3000 }
        );
      } else {
        getIPLocation();
      }
    };

    detectLocation();
  }, []);

  // Helper function to add/remove user location marker and circle
  const addUserLocationMarker = (location: [number, number]) => {
    if (!map.current || !map.current.isStyleLoaded()) return;
    
    // Add marker
    if (userMarker.current) {
      userMarker.current.setLngLat(location);
    } else {
      const el = document.createElement("div");
      el.className = "user-location-marker";
      el.style.width = "20px";
      el.style.height = "20px";
      el.style.borderRadius = "50%";
      el.style.backgroundColor = "#4285f4";
      el.style.border = "3px solid white";
      el.style.boxShadow = "0 0 10px rgba(66, 133, 244, 0.5)";
      userMarker.current = new mapboxgl.Marker(el).setLngLat(location).addTo(map.current);
    }
    
    // Add radius circle only if style is loaded
    try {
      if (radiusCircle.current && map.current.getLayer(radiusCircle.current)) {
        map.current.removeLayer(radiusCircle.current);
        map.current.removeSource(radiusCircle.current);
      }
      const circleId = 'user-radius-circle';
      radiusCircle.current = circleId;
      map.current.addSource(circleId, {
        type: 'geojson',
        data: {
          type: 'Feature',
          geometry: {
            type: 'Point',
            coordinates: location
          },
          properties: {}
        }
      });
      map.current.addLayer({
        id: circleId,
        type: 'circle',
        source: circleId,
        paint: {
          'circle-radius': {
            stops: [
              [0, 0],
              [20, metersToPixelsAtMaxZoom(radius, location[1])]
            ],
            base: 2
          },
          'circle-color': '#4285f4',
          'circle-opacity': 0.1,
          'circle-stroke-width': 2,
          'circle-stroke-color': '#4285f4',
          'circle-stroke-opacity': 0.3
        }
      });
    } catch (e) {
      console.log("[MapView] Circle not added yet, style still loading");
    }
  };

  const removeUserLocationMarker = () => {
    if (userMarker.current) {
      userMarker.current.remove();
      userMarker.current = null;
    }
    if (radiusCircle.current && map.current) {
      if (map.current.getLayer(radiusCircle.current)) {
        map.current.removeLayer(radiusCircle.current);
      }
      if (map.current.getSource(radiusCircle.current)) {
        map.current.removeSource(radiusCircle.current);
      }
      radiusCircle.current = null;
    }
  };

  // Toggle user location visibility
  useEffect(() => {
    console.log("[MapView] Location visibility effect:", { 
      showUserLocation, 
      hasUserLocation: !!userLocation, 
      hasMap: !!map.current 
    });
    
    if (!userLocation || !map.current || !map.current.isStyleLoaded()) {
      console.log("[MapView] Skipping marker update - not ready yet");
      return;
    }
    
    if (showUserLocation) {
      console.log("[MapView] Adding user location marker");
      addUserLocationMarker(userLocation);
    } else {
      console.log("[MapView] Removing user location marker");
      removeUserLocationMarker();
    }
  }, [showUserLocation, userLocation, radius, loading]);
  const handleGetLocation = async () => {
    if (!userLocation) {
      alert("⏳ Konum tespit ediliyor...");
      return;
    }
    
    // Toggle showUserLocation and save to localStorage
    const newState = !showUserLocation;
    setShowUserLocation(newState);
    localStorage.setItem('showUserLocation', String(newState));
    
    if (newState) {
      // Fly to user location
      map.current?.flyTo({ center: userLocation, zoom: 14, duration: 2000 });
      alert(`📍 Konumunuz gösteriliyor`);
    } else {
      alert("🔒 Konum gizlendi");
    }
  };

  // Initialize map
  useEffect(() => {
    if (!mapContainer.current) {
      console.log("[MapView Init] mapContainer.current is null");
      return;
    }

    // Wait for container to have height before initializing map
    const initMap = () => {
      const containerHeight = mapContainer.current?.offsetHeight;
      console.log("[MapView Init] Container height:", containerHeight);
      
      if (!containerHeight || containerHeight === 0) {
        console.log("[MapView Init] Container height is 0, retrying...");
        setTimeout(initMap, 100);
        return;
      }

      console.log("[MapView Init] Initializing Mapbox map...");
      console.log("[MapView Init] Token:", MAPBOX.token ? "Present" : "Missing");
      console.log("[MapView Init] Center:", center);

      const initialStyle = themeMapStyle();
      setStyle(initialStyle);
      map.current = new mapboxgl.Map({
        container: mapContainer.current!,
        style: MAPBOX.styles[initialStyle],
        center: center,
        zoom: 13,
        projection: projection,
      });

      map.current.addControl(new mapboxgl.NavigationControl(), "bottom-right");
      map.current.addControl(new mapboxgl.FullscreenControl(), "bottom-right");

      map.current.on("load", () => {
        console.log("[MapView Init] Map loaded successfully");
        setLoading(false);
      });

      map.current.on("error", (e) => {
        console.error("[MapView Init] Map error:", e);
      });
    };

    initMap();

    return () => {
      console.log("[MapView Init] Cleaning up map");
      markers.current.forEach(m => m.remove());
      userMarker.current?.remove();
      map.current?.remove();
    };
  }, []);

  // Geocode OR POI name search
  // Don't hold the search hostage to geolocation: use the last known location
  // right away, or search without one after a short grace period.
  const [locationGraceOver, setLocationGraceOver] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setLocationGraceOver(true), 350);
    return () => clearTimeout(t);
  }, []);
  const searchedFor = useRef<string>("");

  useEffect(() => {
    if (!query.trim()) return;
    if (!userLocation && !locationGraceOver) return;
    // Search once per query (a late location fix shouldn't re-run it).
    if (searchedFor.current === query) return;
    searchedFor.current = query;

    const searchByName = async () => {
      try {
        const params = new URLSearchParams({ q: query, limit: "30" });
        if (userLocation) {
          params.set("lat", String(userLocation[1]));
          params.set("lon", String(userLocation[0]));
        }
        const data = await fetch(`${API.mapsSearch}?${params.toString()}`).then(r => (r.ok ? r.json() : null));
        const places: POIResult[] = data?.results ?? [];
        setResults(places);
        if (!places.length || !map.current) return;

        const first = places[0];
        const firstCenter: [number, number] = [first.coordinates.lng, first.coordinates.lat];
        setCenter(firstCenter);
        // Several nearby matches (e.g. "kebapçı"): show them all. A single place: fly to it.
        const nearby = places.filter(p => (p.distance ?? Infinity) < 25000);
        if (nearby.length > 1) {
          const bounds = new mapboxgl.LngLatBounds();
          nearby.forEach(p => bounds.extend([p.coordinates.lng, p.coordinates.lat]));
          map.current.fitBounds(bounds, { padding: 80, maxZoom: 16, duration: 900 });
        } else {
          const zoom = first.kind === "place" ? 11 : first.kind === "address" ? 16 : 16;
          map.current.flyTo({ center: firstCenter, zoom, duration: 900 });
        }
      } catch (error) {
        console.error("[MapView] Search error:", error);
        setResults([]);
      }
    };

    searchByName();
  }, [query, userLocation, locationGraceOver]);

  // Search POI
  useEffect(() => {
    if (!center) return;
    
    // If there's a query, don't do automatic search - query search will handle it
    if (query.trim()) return;

    const searchPOI = async () => {
      try {
        const url = `${API.mapsPoi}?lat=${center[1]}&lon=${center[0]}&radius=${radius}&category=${selectedCategory}&limit=1000`;
        console.log("[MapView POI] Fetching:", url);
        
        const res = await fetch(url);
        console.log("[MapView POI] Response status:", res.status, res.statusText);
        
        if (!res.ok) {
          console.error("[MapView POI] Response not OK:", res.status);
          setResults([]);
          return;
        }
        
        const data = await res.json();
        console.log("[MapView POI] Data received:", data);
        console.log("[MapView POI] Results count:", data.results?.length);
        
        setResults(data.results || []);
        console.log("[MapView POI] State updated with results");
      } catch (error) {
        console.error("[MapView POI] Error:", error);
        setResults([]);
      }
    };

    searchPOI();
  }, [center, selectedCategory, radius]);

  // Update markers
  useEffect(() => {
    if (!map.current) {
      console.log("[MapView Markers] Map not initialized yet");
      return;
    }

    console.log("[MapView Markers] Updating markers, results count:", results.length);

    // Remove old markers
    markers.current.forEach(m => m.remove());
    markers.current = [];

    // Add new markers
    results.forEach(poi => {
      console.log("[MapView Markers] Adding marker for:", poi.name, poi.coordinates);
      const el = document.createElement("div");
      el.className = "poi-marker";
      el.style.width = "32px";
      el.style.height = "32px";
      el.style.borderRadius = "50%";
      el.style.backgroundColor = "#3b82f6";
      el.style.border = "3px solid white";
      el.style.cursor = "pointer";
      el.style.boxShadow = "0 2px 8px rgba(0,0,0,0.3)";
      
      el.addEventListener("click", () => {
        setSelectedPOI(poi);
        map.current?.flyTo({
          center: [poi.coordinates.lng, poi.coordinates.lat],
          zoom: 16,
          duration: 1000
        });
      });

      const marker = new mapboxgl.Marker(el)
        .setLngLat([poi.coordinates.lng, poi.coordinates.lat])
        .addTo(map.current!);

      markers.current.push(marker);
    });

    console.log("[MapView Markers] Total markers added:", markers.current.length);
  }, [results]);

  // Update projection
  useEffect(() => {
    if (!map.current || !map.current.isStyleLoaded()) return;
    map.current.setProjection(projection);
  }, [projection]);

  // Follow OS / site theme changes until a style is picked by hand.
  useEffect(() => {
    const follow = () => { if (!stylePicked.current) setStyle(themeMapStyle()); };
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    mq.addEventListener("change", follow);
    window.addEventListener("rover-settings-changed", follow);
    return () => {
      mq.removeEventListener("change", follow);
      window.removeEventListener("rover-settings-changed", follow);
    };
  }, []);

  // Update style
  useEffect(() => {
    if (!map.current || !map.current.isStyleLoaded()) return;
    const styleMap: Record<string, string> = {
      streets: MAPBOX.styles.streets,
      outdoors: MAPBOX.styles.outdoors,
      light: MAPBOX.styles.light,
      dark: MAPBOX.styles.dark,
      satellite: MAPBOX.styles.satellite,
      satelliteStreets: MAPBOX.styles.satelliteStreets,
    };
    map.current.setStyle(styleMap[style] || MAPBOX.styles.streets);
  }, [style]);

  return (
    <div className="absolute inset-0 bg-[#171717]">
      {/* Map Container */}
      <div ref={mapContainer} className="absolute inset-0 h-full w-full" />

      {/* Top Controls */}
      <div className="absolute top-4 left-4 right-4 flex items-center justify-between gap-4 z-10">
        {/* Projection Toggle */}
        <div className="flex items-center gap-2 bg-[#202124] border border-white/10 rounded-xl p-2 shadow-lg">
          <button
            onClick={() => setProjection("globe")}
            className={clsx(
              "px-3 py-2 rounded-lg text-xs font-bold uppercase tracking-wider transition-all",
              projection === "globe"
                ? "bg-blue-600 text-white"
                : "text-gray-400 hover:text-white hover:bg-white/5"
            )}
          >
            <GlobeIcon className="w-4 h-4" />
          </button>
          <button
            onClick={() => setProjection("mercator")}
            className={clsx(
              "px-3 py-2 rounded-lg text-xs font-bold uppercase tracking-wider transition-all",
              projection === "mercator"
                ? "bg-blue-600 text-white"
                : "text-gray-400 hover:text-white hover:bg-white/5"
            )}
          >
            <MapIcon className="w-4 h-4" />
          </button>
        </div>

        {/* Location Button */}
        <button
          onClick={handleGetLocation}
          title="Get My Location"
          className="px-4 py-2 bg-[#202124] border border-white/10 rounded-xl text-white hover:bg-blue-600 transition-all shadow-lg"
        >
          <Navigation className="w-5 h-5" />
        </button>
      </div>

      {/* Settings Panel */}
      <AnimatePresence>
        {isSettingsOpen && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 20 }}
            className="absolute left-[25.5rem] bottom-20 w-80 bg-[#202124] border border-white/10 rounded-2xl shadow-2xl p-4 z-20 max-h-[calc(100vh-200px)] overflow-y-auto"
          >
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-sm font-bold text-white uppercase tracking-wider">Map Settings</h3>
              <button onClick={() => setIsSettingsOpen(false)} className="text-gray-400 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Style Selection */}
            <div className="mb-4">
              <label className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-2 block">Style</label>
              <div className="grid grid-cols-2 gap-2">
                {["streets", "outdoors", "light", "dark", "satellite"].map(s => (
                  <button
                    key={s}
                    onClick={() => { stylePicked.current = true; setStyle(s); }}
                    className={clsx(
                      "px-3 py-2 rounded-lg text-xs font-medium capitalize transition-all",
                      style === s
                        ? "bg-blue-600 text-white"
                        : "bg-white/5 text-gray-400 hover:text-white hover:bg-white/10"
                    )}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Results List */}
      <div className="absolute left-4 bottom-4 top-20 w-96 bg-[#202124] border border-white/10 rounded-2xl shadow-2xl overflow-hidden z-10 flex flex-col">
        <div className="p-4 border-b border-white/10 flex-shrink-0">
          <h3 className="text-sm font-bold text-white uppercase tracking-wider">
            {results.length} Results
          </h3>
        </div>
        <div className="overflow-y-auto flex-1">
          {results.map(poi => (
            <button
              key={poi.id}
              onClick={() => {
                setSelectedPOI(poi);
                map.current?.flyTo({
                  center: [poi.coordinates.lng, poi.coordinates.lat],
                  zoom: 16,
                  duration: 1000
                });
              }}
              className={clsx(
                "w-full p-4 text-left border-b border-white/5 hover:bg-white/5 transition-all",
                selectedPOI?.id === poi.id && "bg-blue-600/10 border-l-4 border-l-blue-600"
              )}
            >
              <div className="flex items-start gap-3">
                {poi.image ? (
                  <img 
                    src={poi.image} 
                    alt={poi.name}
                    className="w-16 h-16 rounded-lg object-cover shrink-0"
                    onError={(e) => {
                      // Fallback to icon if image fails
                      const target = e.target as HTMLImageElement;
                      target.style.display = 'none';
                      const parent = target.parentElement;
                      if (parent) {
                        const icon = document.createElement('div');
                        icon.className = 'w-16 h-16 rounded-lg bg-blue-600 flex items-center justify-center shrink-0';
                        icon.innerHTML = '<svg class="w-8 h-8 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z"/><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 11a3 3 0 11-6 0 3 3 0 016 0z"/></svg>';
                        parent.insertBefore(icon, target);
                      }
                    }}
                  />
                ) : (
                  <div className="w-16 h-16 rounded-lg bg-blue-600 flex items-center justify-center shrink-0">
                    <MapPin className="w-8 h-8 text-white" />
                  </div>
                )}
                <div className="flex-1 min-w-0">
                  <h4 className="text-sm font-bold text-white truncate">{poi.name}</h4>
                  {poi.address && (
                    <p className="text-xs text-gray-400 truncate mt-1">{poi.address}</p>
                  )}
                  {poi.cuisine && (
                    <p className="text-xs text-blue-400 mt-1">{poi.cuisine}</p>
                  )}
                  {poi.opening_hours && (
                    <p className="text-xs text-gray-500 mt-1">{poi.opening_hours}</p>
                  )}
                  {poi.distance && (
                    <p className="text-xs text-gray-500 mt-1">📍 {(poi.distance / 1000).toFixed(1)} km</p>
                  )}
                </div>
              </div>
            </button>
          ))}
        </div>
      </div>

      {/* Settings Button - Next to Results (icon only) */}
      <div className="absolute left-[25.5rem] bottom-4 z-10 flex flex-col gap-2">
        <button
          onClick={() => setIsSettingsOpen(!isSettingsOpen)}
          className="p-3 bg-blue-600 hover:bg-blue-700 rounded-xl text-white transition-all shadow-2xl border border-white/10"
          title="Settings"
        >
          <Layers className="w-5 h-5" />
        </button>
      </div>

      {/* Selected POI Info */}
      <AnimatePresence>
        {selectedPOI && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 20 }}
            className="absolute bottom-4 right-4 w-96 bg-[#202124] border border-white/10 rounded-2xl shadow-2xl p-6 z-20"
          >
            <button
              onClick={() => setSelectedPOI(null)}
              className="absolute top-4 right-4 text-gray-400 hover:text-white"
            >
              <X className="w-5 h-5" />
            </button>
            
            {selectedPOI.image && (
              <div className="relative w-full h-56 mb-4 rounded-xl overflow-hidden bg-gray-800">
                <img 
                  src={selectedPOI.image} 
                  alt={selectedPOI.name}
                  className="w-full h-full object-cover"
                  onError={(e) => {
                    const target = e.target as HTMLImageElement;
                    target.style.display = 'none';
                    const parent = target.parentElement;
                    if (parent) {
                      parent.innerHTML = '<div class="w-full h-full flex items-center justify-center"><svg class="w-16 h-16 text-gray-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z"/></svg></div>';
                    }
                  }}
                />
              </div>
            )}
            
            <h3 className="text-xl font-bold text-white mb-4">{selectedPOI.name}</h3>
            {selectedPOI.distance && (
              <p className="text-sm text-blue-400 mb-2">📍 {(selectedPOI.distance / 1000).toFixed(1)} km away</p>
            )}
            {selectedPOI.address && (
              <p className="text-sm text-gray-300 mb-2">📍 {selectedPOI.address}</p>
            )}
            {selectedPOI.phone && (
              <p className="text-sm text-gray-300 mb-2">📞 {selectedPOI.phone}</p>
            )}
            {selectedPOI.website && (
              <a
                href={selectedPOI.website}
                target="_blank"
                rel="noopener noreferrer"
                className="text-sm text-blue-400 hover:text-blue-300 underline mb-2 block"
              >
                🌐 Website
              </a>
            )}
            {selectedPOI.opening_hours && (
              <p className="text-sm text-gray-300 mb-2">🕐 {selectedPOI.opening_hours}</p>
            )}
            {selectedPOI.description && (
              <p className="text-sm text-gray-400 mt-4">{selectedPOI.description}</p>
            )}
          </motion.div>
        )}
      </AnimatePresence>

      {loading && (
        <div className="absolute inset-0 flex items-center justify-center bg-black/50 z-30">
          <div className="text-white text-lg font-bold">Loading Map...</div>
        </div>
      )}
    </div>
  );
}
