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

export function suggestPlayable<T extends Playable>(catalog: T[], seeds: T[], playingId?: string) {
  const selected = new Set(seeds.map((track) => track.id));
  const seedTags = new Set(seeds.flatMap((track) => track.tags));
  const seedArtists = new Set(seeds.map((track) => track.artist));
  const documentFrequency = new Map<string, number>();
  for (const track of catalog) {
    for (const tag of new Set(track.tags)) {
      documentFrequency.set(tag, (documentFrequency.get(tag) ?? 0) + 1);
    }
  }
  const tagWeight = (tag: string) => 1 + Math.log((catalog.length + 1) / ((documentFrequency.get(tag) ?? 0) + 1));
  const norm = (tags: Iterable<string>) => Math.hypot(...Array.from(tags, tagWeight));
  const seedNorm = norm(seedTags);
  const ranked = catalog
    .filter((track) => !selected.has(track.id) && track.id !== playingId)
    .map((track) => {
      const tags = track.tags.filter((tag) => seedTags.has(tag)).sort((a, b) => tagWeight(b) - tagWeight(a));
      const sameArtist = seedArtists.has(track.artist);
      const cosine = tags.length ? norm(tags) ** 2 / (seedNorm * norm(track.tags)) : 0;
      return { track, tags, sameArtist, score: cosine + Number(sameArtist) * 0.15 };
    })
    .filter(({ score }) => score > 0)
    .sort((left, right) => right.score - left.score || left.track.id.localeCompare(right.track.id, "en"));
  const artists = new Map<string, number>();
  return ranked.filter(({ track }) => {
    const count = artists.get(track.artist) ?? 0;
    artists.set(track.artist, count + 1);
    return count < 2;
  }).slice(0, 6);
}
