export function sourcePillClass(source: string): string {
  const s = source.toLowerCase();
  if (s === "gemini") return "pill pill-source-gemini";
  if (s === "granola") return "pill pill-source-granola";
  if (s === "supernote") return "pill pill-source-supernote";
  if (s === "voice") return "pill pill-source-voice";
  return "pill";
}

export function categoryPillClass(category: string): string {
  const c = category.toLowerCase();
  if (c === "meeting") return "pill pill-cat-meeting";
  if (c === "architecture") return "pill pill-cat-architecture";
  if (c === "research") return "pill pill-cat-research";
  if (c === "idea") return "pill pill-cat-idea";
  if (c === "supernote") return "pill pill-cat-supernote";
  return "pill";
}
