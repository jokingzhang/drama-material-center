import {
  ArrowLeft,
  Check,
  ChevronLeft,
  ChevronRight,
  Clapperboard,
  Film,
  Maximize2,
  Minimize2,
  Pause,
  Play,
  RotateCcw,
  Sparkles,
  Subtitles,
  TriangleAlert,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { DeckThreeStage } from "../components/DeckThreeStage";
import { studioOpsDeckPath, studioOpsPath } from "../lib/routes";
import {
  getStudioOpsDeck,
  getStudioOpsDecks,
  type StudioOpsDeckAspect,
  type StudioOpsDeckDetail,
  type StudioOpsDeckSlide,
  type StudioOpsDeckSummary,
} from "../lib/studioOps";
import "../studioOpsDeck.css";

function getSlideMaxBeat(slide: StudioOpsDeckSlide): number {
  switch (slide.type) {
    case "cold-open":
      return 1;
    case "stat-monolith":
      return Math.max(0, (slide.milestones?.length ?? 1) - 1);
    case "vs-split":
      return Math.max(0, (slide.cards?.length ?? 1) - 1);
    case "redline-rewrite":
      return Math.max(1, (slide.rewrites?.length ?? 1) * 2);
    case "workflow-steps":
      return Math.max(0, (slide.steps?.length ?? 1) - 1);
    case "media-compare":
      return 1;
    case "outro-cta":
      return 1;
    default:
      return 0;
  }
}

export function StudioOpsDeckPage() {
  const navigate = useNavigate();
  const { deckId: rawDeckId } = useParams();
  const requestedDeckId = rawDeckId ? decodeURIComponent(rawDeckId) : "";

  const [decks, setDecks] = useState<StudioOpsDeckSummary[]>([]);
  const [deck, setDeck] = useState<StudioOpsDeckDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [slideIndex, setSlideIndex] = useState(0);
  const [beat, setBeat] = useState(0);
  const [aspect, setAspect] = useState<StudioOpsDeckAspect>("9:16");
  const [recordMode, setRecordMode] = useState(false);
  const [showPrompter, setShowPrompter] = useState(true);
  const [autoPlay, setAutoPlay] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    getStudioOpsDecks(controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        setDecks(res.decks);
        const targetId = requestedDeckId || res.decks[0]?.id || "";
        if (!targetId) {
          setDeck(null);
          setLoading(false);
          return;
        }
        return getStudioOpsDeck(targetId, controller.signal).then((detail) => {
          if (controller.signal.aborted) return;
          setDeck(detail);
          setAspect(detail.aspectRatio);
          setSlideIndex(0);
          setBeat(0);
          setAutoPlay(false);
          setLoading(false);
        });
      })
      .catch((reason) => {
        if (reason instanceof DOMException && reason.name === "AbortError") return;
        if (!controller.signal.aborted) {
          setError(reason instanceof Error ? reason.message : "无法读取分享演播模板");
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [requestedDeckId]);

  const currentSlide = deck?.slides[slideIndex] ?? null;
  const maxBeat = currentSlide ? getSlideMaxBeat(currentSlide) : 0;

  const stepForward = useCallback(() => {
    if (!deck || !currentSlide) return;
    if (beat < maxBeat) {
      setBeat((b) => b + 1);
      return;
    }
    if (slideIndex < deck.slides.length - 1) {
      setSlideIndex((idx) => idx + 1);
      setBeat(0);
    } else {
      setAutoPlay(false);
    }
  }, [beat, currentSlide, deck, maxBeat, slideIndex]);

  const stepBackward = useCallback(() => {
    if (!deck) return;
    if (beat > 0) {
      setBeat((b) => b - 1);
      return;
    }
    if (slideIndex > 0) {
      const prevIdx = slideIndex - 1;
      const prevSlide = deck.slides[prevIdx];
      setSlideIndex(prevIdx);
      setBeat(prevSlide ? getSlideMaxBeat(prevSlide) : 0);
    }
  }, [beat, deck, slideIndex]);

  const restart = useCallback(() => {
    setSlideIndex(0);
    setBeat(0);
    setAutoPlay(false);
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.target instanceof HTMLInputElement || event.target instanceof HTMLSelectElement) return;
      if (event.code === "Space" || event.key === "ArrowRight") {
        event.preventDefault();
        stepForward();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        stepBackward();
      } else if (event.key === "r" || event.key === "R") {
        setRecordMode((prev) => !prev);
      } else if (event.key === "Escape") {
        setRecordMode(false);
      } else if (event.key === "t" || event.key === "T") {
        setShowPrompter((prev) => !prev);
      } else if (event.key === "p" || event.key === "P") {
        setAutoPlay((prev) => !prev);
      } else if (event.key === "0") {
        restart();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [restart, stepBackward, stepForward]);

  useEffect(() => {
    if (!autoPlay || !currentSlide || !deck) return;
    const totalBeats = maxBeat + 1;
    const baseSec = currentSlide.durationSec ?? 10;
    const beatMs =
      currentSlide.type === "cold-open" && beat === 0
        ? 1800
        : Math.max(1600, Math.round((baseSec * 1000) / totalBeats));
    const timer = window.setTimeout(() => {
      stepForward();
    }, beatMs);
    return () => window.clearTimeout(timer);
  }, [autoPlay, beat, currentSlide, deck, maxBeat, stepForward]);

  const totalProgress = useMemo(() => {
    if (!deck || deck.slides.length === 0) return 0;
    const frac = maxBeat > 0 ? beat / (maxBeat + 1) : 0;
    return Math.min(100, ((slideIndex + frac + 0.12) / deck.slides.length) * 100);
  }, [beat, deck, maxBeat, slideIndex]);

  const isColdBoring = currentSlide?.type === "cold-open" && beat === 0;

  return (
    <div className={`deck-shell${recordMode ? " is-record-mode" : ""}`}>
      {!recordMode && (
        <header className="deck-topbar">
          <div className="deck-topbar-left">
            <Link className="deck-btn" to={studioOpsPath("accounts")}>
              <ArrowLeft size={15} />
              返回运营管家
            </Link>
            <div className="deck-brand">
              <Clapperboard size={16} />
              <strong>3D 分享演播台</strong>
              <span className="deck-pill-badge">Three.js · 反差片场</span>
            </div>
            {decks.length > 0 && (
              <select
                className="deck-select"
                aria-label="选择期数模板"
                value={deck?.id ?? ""}
                onChange={(event) => navigate(studioOpsDeckPath(event.target.value))}
              >
                {decks.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.episode} · {item.title}
                  </option>
                ))}
              </select>
            )}
          </div>

          <div className="deck-topbar-right">
            <div className="deck-seg-group" role="group" aria-label="画幅切换">
              {(["9:16", "3:4", "16:9"] as StudioOpsDeckAspect[]).map((ratio) => (
                <button
                  key={ratio}
                  type="button"
                  className={`deck-seg-btn${aspect === ratio ? " is-active" : ""}`}
                  onClick={() => setAspect(ratio)}
                >
                  {ratio === "9:16" ? "9:16 竖屏" : ratio === "3:4" ? "3:4 封面" : "16:9 横屏"}
                </button>
              ))}
            </div>

            <button
              type="button"
              className={`deck-btn${autoPlay ? " is-accent" : ""}`}
              onClick={() => setAutoPlay((prev) => !prev)}
              title="自动演播 (P)"
            >
              {autoPlay ? <Pause size={15} /> : <Play size={15} />}
              {autoPlay ? "暂停" : "自动播"}
            </button>

            <button
              type="button"
              className={`deck-btn${showPrompter ? " is-active" : ""}`}
              onClick={() => setShowPrompter((prev) => !prev)}
              title="切换画外提词器 (T)"
            >
              <Subtitles size={15} />
              提词器
            </button>

            <button
              type="button"
              className="deck-btn is-primary"
              onClick={() => setRecordMode(true)}
              title="纯净录屏模式，适合 Screen Studio 框录 (R)"
            >
              <Maximize2 size={15} />
              纯净录屏 (R)
            </button>
          </div>
        </header>
      )}

      {recordMode && (
        <button
          type="button"
          className="deck-exit-record"
          onClick={() => setRecordMode(false)}
          title="退出纯净录屏 (Esc / R)"
        >
          <Minimize2 size={14} /> 退出录屏 (Esc)
        </button>
      )}

      <main className="deck-workspace">
        {loading ? (
          <div className="deck-empty">正在加载 3D 演播舞台…</div>
        ) : error ? (
          <div className="deck-empty is-error">{error}</div>
        ) : !deck || !currentSlide ? (
          <div className="deck-empty">
            <Film size={32} />
            <strong>ops-workspace/decks/ 下暂无演示 JSON</strong>
            <p>放入 <code>ep01-script-models.json</code> 等期数脚本即可一键生成 3D 演播页面。</p>
          </div>
        ) : (
          <>
            <section className="deck-stage-column">
              <div
                className={`deck-stage-frame aspect-${aspect.replace(":", "-")}${isColdBoring ? " is-boring" : ""}${currentSlide.type === "stat-monolith" ? " is-light-monolith" : ""}`}
                onClick={stepForward}
                role="button"
                tabIndex={0}
                aria-label="点击或按空格推进下一拍"
              >
                <DeckThreeStage slideType={currentSlide.type} beat={beat} slideIndex={slideIndex} />
                {!isColdBoring && <div className="deck-film-grain" aria-hidden="true" />}

                {/* Cinema corner HUD */}
                {!isColdBoring && (
                  <div className="deck-hud-top">
                    <span className="deck-hud-brand">
                      <span className="deck-rec-dot" />
                      {deck.authorHandle || "兜导AIGC"} · {deck.episode}
                    </span>
                    <span className="deck-hud-scene">
                      {String(slideIndex + 1).padStart(2, "0")} / {String(deck.slides.length).padStart(2, "0")}
                    </span>
                  </div>
                )}

                {/* Crisp 2D editorial overlay synced with 3D Three.js choreography */}
                <div className="deck-overlay" key={currentSlide.id}>
                  {currentSlide.type === "cold-open" && (
                    <div className={`slide-cold-open${beat >= 1 ? " is-broken" : ""}`}>
                      <div className="cold-boring-layer">
                        <h1>{currentSlide.boringTitle}</h1>
                        {currentSlide.boringSubtitle && <p>{currentSlide.boringSubtitle}</p>}
                        <span className="cold-boring-num">1</span>
                        <div className="cold-boring-bar" />
                      </div>
                      <div className="cold-cinema-layer">
                        {currentSlide.kicker && <span className="deck-kicker">{currentSlide.kicker}</span>}
                        <h1 className="cinema-hook-title">
                          <span>{currentSlide.hookTitle}</span>
                          {currentSlide.hookAccent && <em className="cinema-hook-accent">{currentSlide.hookAccent}</em>}
                        </h1>
                        {currentSlide.hookSubtitle && <p className="cinema-hook-sub">{currentSlide.hookSubtitle}</p>}
                        <div className="cinema-slate-strip">
                          <span>{deck.seriesName || "AI 短剧实测系列"}</span>
                          <span>REAL PRODUCTION LOG</span>
                        </div>
                      </div>
                    </div>
                  )}

                  {currentSlide.type === "stat-monolith" && (
                    <div className="slide-monolith">
                      {currentSlide.kicker && <span className="deck-kicker">{currentSlide.kicker}</span>}
                      <div className="monolith-hero">
                        <strong className="monolith-num">{currentSlide.heroValue}</strong>
                        {currentSlide.heroUnit && <span className="monolith-unit">{currentSlide.heroUnit}</span>}
                      </div>
                      {currentSlide.headline && <h2 className="deck-headline">{currentSlide.headline}</h2>}
                      {currentSlide.subline && <p className="deck-subline">{currentSlide.subline}</p>}

                      <div className="monolith-milestones">
                        {(currentSlide.milestones ?? []).map((item, idx) => {
                          const visible = idx <= beat;
                          const isCurrent = idx === Math.min(beat, (currentSlide.milestones?.length ?? 1) - 1);
                          return (
                            <div
                              key={item.label}
                              className={`monolith-row${visible ? " is-visible" : ""}${isCurrent ? " is-current" : ""}${item.highlight ? " is-highlight" : ""}`}
                            >
                              <div className="monolith-row-head">
                                <span className="monolith-label">{item.label}</span>
                                <strong className="monolith-val">{item.value}</strong>
                              </div>
                              {item.note && <p className="monolith-note">{item.note}</p>}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {currentSlide.type === "vs-split" && (
                    <div className="slide-vs">
                      {currentSlide.kicker && <span className="deck-kicker">{currentSlide.kicker}</span>}
                      {currentSlide.headline && <h2 className="deck-headline">{currentSlide.headline}</h2>}

                      <div className="vs-cards">
                        {(currentSlide.cards ?? []).map((card, idx) => {
                          const revealed = idx <= beat;
                          const active = idx === Math.min(beat, (currentSlide.cards?.length ?? 1) - 1);
                          return (
                            <article
                              key={card.badge}
                              className={`vs-card accent-${card.accent ?? "neutral"}${revealed ? " is-visible" : ""}${active ? " is-active" : ""}`}
                            >
                              <span className="vs-badge">{card.badge}</span>
                              <h3>{card.title}</h3>
                              {card.quote && (
                                <blockquote className="vs-quote">
                                  {card.quote}
                                  {card.quoteSource && <cite>— {card.quoteSource}</cite>}
                                </blockquote>
                              )}
                              <ul className="vs-points">
                                {card.points.map((pt, ptIdx) => (
                                  <li key={ptIdx} className={`is-${pt.kind}`}>
                                    {pt.kind === "pro" ? <Check size={14} /> : <TriangleAlert size={14} />}
                                    <span>{pt.text}</span>
                                  </li>
                                ))}
                              </ul>
                            </article>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {currentSlide.type === "redline-rewrite" && (
                    <div className="slide-redline">
                      {currentSlide.kicker && <span className="deck-kicker">{currentSlide.kicker}</span>}
                      {currentSlide.headline && <h2 className="deck-headline">{currentSlide.headline}</h2>}

                      <div className="redline-stack">
                        {(currentSlide.rewrites ?? []).map((rw, idx) => {
                          const slashBeat = idx * 2 + 1;
                          const rewriteBeat = idx * 2 + 2;
                          const slashed = beat >= slashBeat;
                          const rewritten = beat >= rewriteBeat;
                          return (
                            <div key={idx} className="redline-pair">
                              <div className={`redline-before${slashed ? " is-slashed" : ""}`}>
                                <span className="redline-tag is-bad">{rw.beforeLabel}</span>
                                <p className="redline-text">
                                  <span>{rw.beforeText}</span>
                                  <i className="redline-strike" aria-hidden="true" />
                                </p>
                                {rw.beforeIssue && <small className="redline-issue">{rw.beforeIssue}</small>}
                              </div>

                              <div className={`redline-after${rewritten ? " is-visible" : ""}`}>
                                <div className="redline-after-head">
                                  <span className="redline-tag is-good">{rw.afterLabel}</span>
                                  {rw.ruleTag && <span className="redline-rule">{rw.ruleTag}</span>}
                                </div>
                                <p className="redline-after-text">{rw.afterText}</p>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {currentSlide.type === "media-compare" && currentSlide.mediaCompare && (
                    <div className="slide-media">
                      {currentSlide.kicker && <span className="deck-kicker">{currentSlide.kicker}</span>}
                      <h2 className="deck-headline">{currentSlide.mediaCompare.headline}</h2>
                      <div className="media-grid">
                        {[currentSlide.mediaCompare.before, currentSlide.mediaCompare.after].map((slot, idx) => (
                          <figure
                            key={slot.label}
                            className={`media-slot${idx === 1 ? " is-after" : " is-before"}${idx <= beat ? " is-visible" : ""}`}
                          >
                            <div className="media-slot-head">
                              <span>{slot.label}</span>
                              {slot.badge && <em>{slot.badge}</em>}
                            </div>
                            {slot.kind === "video" ? (
                              <video src={slot.src} autoPlay loop muted playsInline />
                            ) : (
                              <img src={slot.src} alt={slot.label} />
                            )}
                            {slot.caption && <figcaption>{slot.caption}</figcaption>}
                          </figure>
                        ))}
                      </div>
                    </div>
                  )}

                  {currentSlide.type === "workflow-steps" && (
                    <div className="slide-workflow">
                      {currentSlide.kicker && <span className="deck-kicker">{currentSlide.kicker}</span>}
                      {currentSlide.headline && <h2 className="deck-headline">{currentSlide.headline}</h2>}

                      <ol className="wf-list">
                        {(currentSlide.steps ?? []).map((step, idx) => {
                          const active = idx <= beat;
                          const current = idx === Math.min(beat, (currentSlide.steps?.length ?? 1) - 1);
                          return (
                            <li key={step.num} className={`wf-item${active ? " is-visible" : ""}${current ? " is-current" : ""}`}>
                              <span className="wf-num">{step.num}</span>
                              <div className="wf-body">
                                <div className="wf-head">
                                  <h3>{step.title}</h3>
                                  {step.tag && <span className="wf-tag">{step.tag}</span>}
                                </div>
                                <p>{step.detail}</p>
                              </div>
                            </li>
                          );
                        })}
                      </ol>
                    </div>
                  )}

                  {currentSlide.type === "outro-cta" && (
                    <div className="slide-outro">
                      {currentSlide.kicker && <span className="deck-kicker">{currentSlide.kicker}</span>}

                      <div className="outro-pack-card">
                        <div className="outro-pack-head">
                          <Sparkles size={17} />
                          <div>
                            <h2>{currentSlide.packTitle}</h2>
                            {currentSlide.packSubtitle && <p>{currentSlide.packSubtitle}</p>}
                          </div>
                        </div>
                        <ul className="outro-pack-list">
                          {(currentSlide.packItems ?? []).map((item) => (
                            <li key={item}>{item}</li>
                          ))}
                        </ul>
                        {currentSlide.ctaBadge && <div className="outro-cta-badge">{currentSlide.ctaBadge}</div>}
                      </div>

                      {currentSlide.question && (
                        <div className={`outro-question${beat >= 1 ? " is-visible" : ""}`}>
                          <span>评论区聊聊</span>
                          <p>{currentSlide.question}</p>
                        </div>
                      )}
                      {currentSlide.footnote && <p className="outro-footnote">{currentSlide.footnote}</p>}
                    </div>
                  )}
                </div>

                {/* Hairline cinema progress bar */}
                {!isColdBoring && (
                  <div className="deck-progress-track">
                    <div className="deck-progress-fill" style={{ width: `${totalProgress}%` }} />
                  </div>
                )}
              </div>

              {!recordMode && (
                <div className="deck-controls-bar">
                  <button type="button" className="deck-icon-btn" onClick={restart} title="回到开头 (0)">
                    <RotateCcw size={15} />
                  </button>
                  <button type="button" className="deck-icon-btn" onClick={stepBackward} title="上一拍 (←)">
                    <ChevronLeft size={17} />
                  </button>
                  <div className="deck-dots">
                    {deck.slides.map((s, idx) => (
                      <button
                        key={s.id}
                        type="button"
                        className={`deck-dot${idx === slideIndex ? " is-active" : ""}`}
                        title={`${idx + 1}. ${s.kicker || s.type}`}
                        onClick={() => {
                          setSlideIndex(idx);
                          setBeat(0);
                        }}
                      />
                    ))}
                  </div>
                  <button type="button" className="deck-icon-btn" onClick={stepForward} title="下一拍 (Space / →)">
                    <ChevronRight size={17} />
                  </button>
                  <span className="deck-beat-meta">
                    第 {slideIndex + 1}/{deck.slides.length} 页 · 节拍 {beat + 1}/{maxBeat + 1}
                  </span>
                </div>
              )}
            </section>

            {!recordMode && showPrompter && (
              <aside className="deck-prompter" aria-label="画外提词器（录屏时只框录左侧舞台）">
                <div className="deck-prompter-head">
                  <strong>画外提词器</strong>
                  <span>Screen Studio 只框选左侧舞台即可</span>
                </div>

                <div className="deck-prompter-card">
                  <span className="deck-prompter-label">本页口播稿（约 {currentSlide.durationSec ?? 10} 秒）</span>
                  <p className="deck-prompter-voice">{currentSlide.voiceover || "本页暂无口播词。"}</p>
                </div>

                {currentSlide.cueNote && (
                  <div className="deck-prompter-cue">
                    <strong>按拍提示</strong>
                    <p>{currentSlide.cueNote}</p>
                  </div>
                )}

                <div className="deck-prompter-keys">
                  <span><kbd>Space</kbd> / <kbd>→</kbd> 下一拍</span>
                  <span><kbd>←</kbd> 上一拍</span>
                  <span><kbd>R</kbd> 纯净录屏</span>
                  <span><kbd>P</kbd> 自动演播</span>
                  <span><kbd>0</kbd> 回到开头</span>
                </div>

                <div className="deck-prompter-list">
                  <span className="deck-prompter-label">本集大纲（点击跳转）</span>
                  {deck.slides.map((s, idx) => (
                    <button
                      key={s.id}
                      type="button"
                      className={`deck-outline-btn${idx === slideIndex ? " is-active" : ""}`}
                      onClick={() => {
                        setSlideIndex(idx);
                        setBeat(0);
                      }}
                    >
                      <span>{String(idx + 1).padStart(2, "0")}</span>
                      <strong>{s.kicker || s.headline || s.boringTitle || s.type}</strong>
                    </button>
                  ))}
                </div>
              </aside>
            )}
          </>
        )}
      </main>
    </div>
  );
}
