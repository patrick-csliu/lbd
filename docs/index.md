---
hide:
  - navigation
  - toc
search:
  boost: 3          # "what is LBD" finds this page first
---

# LBD

LBD keeps your lab data in one file format, written from any programming language, and LBD
Viewer finds, explores and plots it. It is for anyone who measures or simulates with their own
programs and wants to find a measurement again, look into it, and make figures that match.

![Your programs write .lbd files; the Library manages them, Explore looks into them, Figure makes the figures](assets/three-parts.svg)

- **Library**: every data file under your folders in one list, with search, filters, labels and a
  preview of each.
- **Explore**: look into a file with cursors, cuts, operations and equations, in several panels.
- **Figure**: figures that look the same for every dataset, every program and every year: the same
  size, fonts, line widths, colours and colour scales.

## New to LBD

[How LBD works](getting-started/how-it-works.md) (5 min) →
[Install](getting-started/install.md) (10 min) →
[First start](getting-started/first-start.md) (2 min) →
[Quick start](getting-started/quickstart.md) (25 min)

## Start here, by what you do

| I … | Start with |
|---|---|
| write files from my programs | [Language modules](getting-started/language-modules.md), [Concepts](getting-started/concepts.md), [Save and read a file](programs/save-and-read.md), [Writing while measuring](getting-started/writing-while-measuring.md) |
| look at data every day | [Library](viewer/library.md), [Explore](viewer/explore.md) |
| make figures for a paper | [Figure](viewer/plotting.md), [How styles work](styles/index.md) |
| set LBD up for a lab | [LBD for a lab](getting-started/lab.md), [Several computers](getting-started/several-computers.md) |
| want to know what's new | [What's new](whats-new.md) |
| work on LBD itself | [Developers](developers/index.md), a separate part of these docs |

How these docs are organised and how to search them: [About these docs](getting-started/about-these-docs.md);
the words they use: [Glossary](getting-started/glossary.md). They work offline: LBD Viewer opens its
own copy with **Help** in its top bar.

## Examples

<div class="grid cards" markdown>

-   [![Curves](examples/img/curves_resonator.png)](examples/curves_resonator.md)

    [Curves](examples/curves_resonator.md): save data and settings, plot curves

-   [![Heat map](examples/img/heatmap_single_shot.png)](examples/heatmap_single_shot.md)

    [Heat map](examples/heatmap_single_shot.md): mark points, lines and regions

-   [![Scatter](examples/img/scatter_iq_readout.png)](examples/scatter_iq_readout.md)

    [Scatter](examples/scatter_iq_readout.md): a colour per group of points

-   [![Two panels](examples/img/subplots_wigner.png)](examples/subplots_wigner.md)

    [Two panels](examples/subplots_wigner.md): your own plot next to the tool's

</div>

[All examples](examples/index.md)
