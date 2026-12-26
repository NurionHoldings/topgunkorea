"use client";

import { useEffect } from "react";
import { toneForHandle, type CategoryTone } from "../lib/category-tone";

export default function CategoryField({ tone }: { tone: CategoryTone | null }) {
  useEffect(() => {
    const root = document.querySelector<HTMLElement>(".site");
    if (!root) return;
    const from = new URLSearchParams(window.location.search).get("from") || "";
    const next = toneForHandle(from) || tone;
    if (next) root.dataset.tone = next;
    else delete root.dataset.tone;
  }, [tone]);
  return null;
}
