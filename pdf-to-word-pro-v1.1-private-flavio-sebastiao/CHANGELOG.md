# Changelog

## [2.3.0] - 2026-09-17

### Added

- Smart PDF analysis metadata before conversion
- Native, OCR and hybrid conversion mode reporting
- Per-file progress bars with clear conversion stages
- Queue counter and one-click queue clearing
- More informative file cards with page count and detected conversion mode
- Professional upload pulse and drag-and-drop motion
- Improved responsive behavior for file actions and conversion controls

### Changed

- Conversion interface now communicates the selected processing path before DOCX generation
- Backend health metadata now exposes smart analysis and individual-download capabilities
- Conversion feedback distinguishes preparation, analysis, conversion and finalization
- V2.3 UI motion remains lightweight and respects reduced-motion preferences

### Maintained

- Individual DOCX downloads with explicit confirmation
- Retry action for failed individual conversions
- OCR detection and processing
- PDF signature validation
- Temporary processing workspace cleanup
- Existing V2.2 interactive UX
- Proprietary project attribution to FLÁVIO SEBASTIÃO

## [2.2.0] - 2026-09-17

### Added

- Interactive per-file conversion states
- Main conversion progress with animated feedback
- Individual progress status for each PDF
- Individual DOCX download buttons for multi-file conversions
- Explicit download confirmation before every DOCX download
- Download control retained by the user instead of automatic downloads
- Retry action for failed individual conversions
- Animated drag-and-drop upload feedback
- Accessible download confirmation dialog with keyboard dismissal
- Reduced-motion support preserved for all new animations

### Changed

- Multi-PDF conversion is now processed as individual PDF → DOCX results
- The interface no longer presents a ZIP as the primary multi-file download flow
- Conversion status communicates which file is being processed and which files are ready

### Maintained

- OCR detection
- PDF validation
- Temporary processing workspace cleanup
- Existing V2.1 reliability improvements
- Proprietary project attribution to FLÁVIO SEBASTIÃO

## [2.1.0] - 2026

### Added

- Conversion progress indicator with clear processing stages
- Improved multi-PDF upload and duplicate prevention
- Upload controls locked during conversion
- Better API error handling and empty-response validation
- Accessible progress and live status semantics
- Reduced-motion support

## [1.1.0] - 2026

### Added

- Proprietary intellectual-property notices
- `NOTICE`
- `SECURITY.md`
- `CONTRIBUTING.md`
- repository security guidance
- private-project documentation
- production hardening checklist

### Maintained

- PDF → DOCX core workflow
- Docker deployment
- FastAPI backend
- premium web interface

## [1.0.0]

Initial PDF → Word V1 release.
