# Design Direction: go.hryalabs.web.id (hryago)

Reading this as: Personal URL shortener and QR generator admin panel for `go.hryalabs.web.id`, unified with the `hryawatch` dark industrial-utility visual language, dial **ENERGY 1 / RHYTHM 2 / MOTION 1**.

## Identity & Purpose
- **Suite Consistency**: Shares the exact palette, surface hierarchy, border discipline, and typographic voice of `hryawatch` (`D:\hryawatch`) as part of the `hryalabs` self-hosted infrastructure tools.
- **Screen Job**: Create a shortlink quickly, copy or export its QR code, and inspect or manage existing links.
- **Identity Motif**: Numbered monospace section headers (`01 / Buat tautan`, `02 / Indeks tautan`), `/` path separator in the header (`hryago / go.hryalabs.web.id`), and crisp `1px` `#2B3139` structural borders.

## Color Palette (from hryawatch, dark-first brand direction, WCAG AA verified)
- Canvas: `#111315`
- Header / Footer Bar: `#14171B`
- Panel Surface: `#181B1F`
- Nested Sub-surface / Input: `#14171A`
- Elevated / Hover: `#20242A` / `#232830`
- Hairline Border: `#2B3139`
- Control Border: `#6B7583`
- Primary Ink: `#F2F4F7`
- Secondary Ink: `#B4BDC9`
- Muted Ink: `#95A0AF`
- Deliberate Accent (primary CTA, active filter, slug link, focus ring): `#E5A93B` (hover `#F0BC56`, active `#D19428`, ink on accent `#111315`)
- Status Signals (real link states only):
  - Aktif: dot `#22C55E`, text `#4ADE80`
  - Nonaktif: dot `#D97706`, text `#FBBF24`
  - Kedaluwarsa / Destructive: dot `#EF4444`, text `#F87171`

## Typography
- **UI & Headings**: `Plus Jakarta Sans`
- **Slugs, URLs, Timestamps, Counters, Section Indices**: `IBM Plex Mono` (`tabular-nums`)

## Layout & Motion
- **RHYTHM 2**: Compact sticky-free header bar, 2-row composer panel (`01`), integrated link index panel (`02`) with inline counts, filters, and search; desktop routing table reflows into stacked cards below `980px`, and modals become bottom sheets on narrow phones (`< 640px`).
- **MOTION 1**: Fast `140ms` hover/active color transitions only, respecting `prefers-reduced-motion: reduce`.
