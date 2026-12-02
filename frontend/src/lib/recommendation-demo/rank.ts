export type DemoTrack = { id: string; genres: string[] };
export type DemoNeighbor = DemoTrack & { similarity: number; listeners: number };
export type DemoResult = DemoTrack & {
  score: number;
  evidence: { seed: string; similarity: number; listeners: number }[];
};

export function rankExamples(
  neighbors: Record<string, DemoNeighbor[]>,
  seeds: string[],
  limit = 10,
): DemoResult[] {
  const selected = new Set(seeds);
  const candidates = new Map<string, DemoResult>();
  for (const seed of selected) {
    for (const edge of neighbors[seed] ?? []) {
      if (selected.has(edge.id)) continue;
      const result = candidates.get(edge.id) ?? {
        id: edge.id,
        genres: edge.genres,
        score: 0,
        evidence: [],
      };
      result.score += edge.similarity;
      result.evidence.push({ seed, similarity: edge.similarity, listeners: edge.listeners });
      candidates.set(edge.id, result);
    }
  }
  return [...candidates.values()]
    .sort((left, right) => right.score - left.score || left.id.localeCompare(right.id, "en"))
    .slice(0, limit);
}

type Playable = { id: string; artist: string; tags: string[] };

export function suggestPlayable<T extends Playable>(catalog: T[], current: T) {
  return catalog
    .filter((track) => track.id !== current.id)
    .map((track) => {
      const tags = track.tags.filter((tag) => current.tags.includes(tag));
      const sameArtist = track.artist === current.artist;
      return { track, tags, sameArtist, score: tags.length + Number(sameArtist) };
    })
    .filter(({ score }) => score > 0)
    .sort((left, right) => right.score - left.score)
    .slice(0, 3);
}
