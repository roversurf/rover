import SearchHeader from "./components/SearchHeader";
import { ReactNode, Suspense } from "react";

export default function SearchLayout({ children }: { children: ReactNode }) {
    return (
        <div className="min-h-[100dvh] bg-[#171717] text-white selection:bg-blue-500/30">
            <Suspense fallback={<div className="h-32 bg-[#171717]/80 w-full border-b border-white/5" />}>
                <SearchHeader />
            </Suspense>
            <main className="px-4 sm:px-8 xl:px-13 pt-8 sm:pt-10 pb-12 max-w-[1625px] mx-auto">
                {children}
            </main>
        </div>
    );
}
