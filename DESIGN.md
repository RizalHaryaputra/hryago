# Design Direction: go.hryalabs.web.id

Reading this as: Personal URL shortener admin dashboard and redirect utility for a single developer (`go.hryalabs.web.id`), in an archival-editorial utility style, dial **ENERGY 1 / RHYTHM 2 / MOTION 1**.

## Identity & Purpose
- **Product**: `go.hryalabs.web.id`, a fast personal shortlink and QR generator.
- **Screen Job**: Create a shortlink in seconds, copy or export its QR code, and inspect or toggle existing links.
- **Wordmark**: Plain typographic `go.hryalabs` (no fabricated logo mark, per R-23).
- **Identity Motif**: Leading `/` slash prefix on every slug (`/cv`, `/github`) and crisp 1px horizontal rules, evoking a personal routing index rather than a generic SaaS template.

## Color Palette (2 core neutrals + 1 deliberate accent, WCAG AA verified)
### Light Mode (Default: warm archival paper reduces glare for daily utility use)
- Background: `#F7F5F0`
- Surface / Card: `#FFFFFF`
- Primary Ink: `#181715`
- Secondary Ink: `#57534E`
- Border: `#D6D1C7` (interactive borders `#8C857B` for 3:1 non-text contrast)
- Accent (primary action & focus): `#B84323` (hover `#963419`, text on accent `#FFFFFF`)

### Dark Mode (Working toggle, persisted in `localStorage`)
- Background: `#141311`
- Surface / Card: `#1E1C19`
- Primary Ink: `#F2EFE9`
- Secondary Ink: `#B8B2A6`
- Border: `#35322D` (interactive borders `#6E685F` for 3:1 non-text contrast)
- Accent (primary action & focus): `#E87854` (hover `#F08D6D`, text on accent `#141311`)

## Typography
- **UI & Headings**: `Plus Jakarta Sans` (clean humanist-geometric readability without falling back to default Inter/Geist/Space Grotesk).
- **Data / Slugs / URLs / Counters**: `IBM Plex Mono` (tabular numeric alignment and clear distinction between `0`/`O` and `1`/`l` in generated slugs).

## Layout & Motion
- **RHYTHM 2**: Asymmetric quick-shorten composer at top, utility filter strip in the middle, dense routing table on desktop that reflows into stacked link cards on tablet and mobile.
- **MOTION 1**: Hover, active, and focus transitions only, wrapped in `prefers-reduced-motion` respect; no decorative loops or page-load animations.
