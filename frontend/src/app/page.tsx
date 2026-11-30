import Link from "next/link";

type HealthResponse = {
  status?: string;
};

async function getBackendStatus(): Promise<"connected" | "disconnected"> {
  const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "");

  if (!apiBaseUrl) {
    return "disconnected";
  }

  try {
    const response = await fetch(`${apiBaseUrl}/health`, {
      cache: "no-store",
      next: { revalidate: 0 },
    });

    if (!response.ok) {
      return "disconnected";
    }

    const data = (await response.json()) as HealthResponse;
    return data.status === "ok" ? "connected" : "disconnected";
  } catch {
    return "disconnected";
  }
}

export default async function Home() {
  const backendStatus = await getBackendStatus();
  const isConnected = backendStatus === "connected";

  return (
    <main>
      <p className="eyebrow">Music Recommendation</p>
      <h1>Khám phá âm nhạc</h1>
      <nav className="search-controls" aria-label="Điều hướng">
        <Link className="back-link" href="/catalog">Tìm và nghe nhạc</Link>
        {process.env.NEXT_PUBLIC_RESEARCH_ENABLED !== "false" && (
          <Link className="back-link" href="/research">Khám phá mô hình Music4All-Onion</Link>
        )}
      </nav>
      <section className="status-panel" aria-label="Backend health status">
        <div className="status-copy">
          <span className="status-label">Backend</span>
          <span className="status-value">
            {isConnected ? "connected" : "disconnected"}
          </span>
        </div>
        <span
          className={`status-indicator ${isConnected ? "connected" : "disconnected"}`}
          aria-hidden="true"
        />
      </section>
    </main>
  );
}
