import { ImageOff } from "lucide-react";
import { useCallback, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { promptReferenceStatusLabel, type PromptReference } from "./PromptReferenceStrip";
import "./ReferenceMedia.css";

interface ReferenceHoverPreviewProps {
  reference: PromptReference;
  anchor: HTMLElement;
}

export interface HoverPreviewRect {
  top: number;
  left: number;
  width: number;
  height: number;
  bottom: number;
  right: number;
}

export interface HoverPreviewPosition {
  left: number;
  top: number;
  placement: "above" | "below";
}

const VIEWPORT_MARGIN = 12;
const ANCHOR_GAP = 10;

export function computeHoverPreviewPosition(
  anchorRect: HoverPreviewRect,
  cardSize: { width: number; height: number },
  viewport: { width: number; height: number },
): HoverPreviewPosition {
  const spaceAbove = anchorRect.top - VIEWPORT_MARGIN - ANCHOR_GAP;
  const spaceBelow = viewport.height - anchorRect.bottom - VIEWPORT_MARGIN - ANCHOR_GAP;
  const placement: "above" | "below" = spaceAbove >= cardSize.height || spaceAbove >= spaceBelow ? "above" : "below";

  const rawLeft = anchorRect.left + anchorRect.width / 2 - cardSize.width / 2;
  const maxLeft = Math.max(VIEWPORT_MARGIN, viewport.width - cardSize.width - VIEWPORT_MARGIN);
  const left = Math.min(Math.max(VIEWPORT_MARGIN, rawLeft), maxLeft);

  const rawTop = placement === "above"
    ? anchorRect.top - cardSize.height - ANCHOR_GAP
    : anchorRect.bottom + ANCHOR_GAP;
  const maxTop = Math.max(VIEWPORT_MARGIN, viewport.height - cardSize.height - VIEWPORT_MARGIN);
  const top = Math.min(Math.max(VIEWPORT_MARGIN, rawTop), maxTop);

  return { left, top, placement };
}

export function ReferenceHoverPreview({ reference, anchor }: ReferenceHoverPreviewProps) {
  const cardRef = useRef<HTMLDivElement>(null);
  const [imageFailed, setImageFailed] = useState(false);
  const [position, setPosition] = useState<HoverPreviewPosition | null>(null);
  const name = reference.label || reference.reference;
  const status = reference.assetStatus ?? "";
  const caution = /^(?:REJECTED|SUPERSEDED|BLOCKED)/.test(status);

  const updatePosition = useCallback(() => {
    const card = cardRef.current;
    if (!card || !anchor.isConnected) return;
    const anchorRect = anchor.getBoundingClientRect();
    const cardRect = card.getBoundingClientRect();
    setPosition(computeHoverPreviewPosition(
      anchorRect,
      { width: cardRect.width || 320, height: cardRect.height || 240 },
      { width: window.innerWidth, height: window.innerHeight },
    ));
  }, [anchor]);

  useLayoutEffect(() => {
    setImageFailed(false);
    updatePosition();
    window.addEventListener("resize", updatePosition);
    return () => window.removeEventListener("resize", updatePosition);
  }, [reference.url, updatePosition]);

  const portalTarget = anchor.closest("dialog") ?? document.body;

  return createPortal(
    <div
      ref={cardRef}
      className={`prompt-reference-hover-card${position ? ` is-ready is-${position.placement}` : ""}`}
      role="tooltip"
      aria-hidden="true"
      style={position ? { left: `${position.left}px`, top: `${position.top}px` } : { left: "-9999px", top: "-9999px" }}
    >
      <div className="prompt-reference-hover-media">
        {!imageFailed && reference.url
          ? <img src={reference.url} alt={name} decoding="async" onLoad={updatePosition} onError={() => setImageFailed(true)} />
          : <span className="prompt-reference-hover-error"><ImageOff size={22} aria-hidden="true" />图片暂无法加载</span>}
      </div>
      <div className="prompt-reference-hover-meta">
        <strong>{name}</strong>
        <div className="prompt-reference-hover-sub">
          {reference.reference && <code>{reference.reference}</code>}
          {reference.version && <span>{reference.version}</span>}
          {status && <span className={caution ? "is-caution" : undefined}>{promptReferenceStatusLabel(status)}</span>}
          <span className="prompt-reference-hover-hint">点击放大</span>
        </div>
      </div>
    </div>,
    portalTarget,
  );
}
