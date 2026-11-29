# Style gallery

The same data drawn in six common styles, each with the style that draws it.

To use one, open its style file below and either paste it into **Edit as JSON…** on the Styles
page, or save it as `<name>.lbd.json` and add it there with **Import…**. A style only lists what
it changes; everything else comes from the built-in defaults. How styles are chosen and layered:
[How styles work](../styles/index.md).

<div class="grid cards" markdown>

-   ![The default style](img/styles_gallery_default.png)

    *Default* (the preset `default`): the journal style, one column, 85 × 64 mm, Arial 10 pt.
    Nothing to change.

-   ![A thesis style](img/styles_gallery_thesis.png)

    *Thesis:* 140 × 90 mm, a serif font, units in brackets.

    ??? example "thesis.lbd.json"

        ```json
        --8<-- "examples/styles/thesis.lbd.json"
        ```

-   ![A talk style](img/styles_gallery_talk.png)

    *Talk:* larger text and thicker lines, for slides.

    ??? example "talk.lbd.json"

        ```json
        --8<-- "examples/styles/talk.lbd.json"
        ```

-   ![An open frame](img/styles_gallery_open-frame.png)

    *Open frame:* no top or right frame, ticks pointing out, no minor ticks.

    ??? example "open-frame.lbd.json"

        ```json
        --8<-- "examples/styles/open-frame.lbd.json"
        ```

</div>

## Two columns

A figure across both columns of a journal page: 170 mm wide.

![Two columns](img/styles_gallery_two-columns.png)

??? example "two-columns.lbd.json"

    ```json
    --8<-- "examples/styles/two-columns.lbd.json"
    ```

## Fixed scales: two files, one colour range

Two days' files drawn with one fixed colour range for the value `signal`, so the same colour means
the same value in both. Without it, each heat map spreads its own range over the whole colour map.
Matching names and ranges: [Fixed scales and unit prefixes](../styles/scales-and-units.md).

![Two heat maps with one colour range](img/styles_gallery_fixed-scales.png)

??? example "fixed-scales.lbd.json"

    ```json
    --8<-- "examples/styles/fixed-scales.lbd.json"
    ```

## The code that draws them

!!! info "Drawing from code is Python only"
    The code below draws with `lbd.plot`, LBD's Python module. From another language, save the data
    in an `.lbd` file and open it in LBD Viewer, which draws the same figure with these styles.

??? example "styles_gallery.py"

    <!-- no-check -->
    ```python
    --8<-- "examples/python/styles_gallery.py"
    ```

To make a style of your own and share it (a preset, a style file, an `.mplstyle` file for plain
matplotlib), see the [Styles example](styles_and_presets.md).
