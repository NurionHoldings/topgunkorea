"use client";

import Link from "next/link";
import { useState } from "react";

export default function SiteMenu({ items }: { items: { href: string; label: string }[] }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="menu-toggle" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
        {open ? "CLOSE" : "MENU"}
      </button>
      <nav className={open ? "links open" : "links"} aria-label="주요 메뉴">
        {items.map((item) => (
          <Link key={item.href + item.label} href={item.href} onClick={() => setOpen(false)}>
            {item.label}
          </Link>
        ))}
      </nav>
    </>
  );
}
