// Shared state for Commandra AI responses across the app (All Tab <-> AI Tab)
// Ensures that if the AI has already generated a response for a query on the All tab,
// switching to the AI tab will instantly show the result without re-fetching or re-animating.

export const aiSharedMemory = new Map<string, {
    response: string;
    history: { q: string; a: string }[];
    isComplete: boolean;
}>();
