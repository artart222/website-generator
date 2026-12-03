# wg-themes

The five themes that ship with website-generator: `minimal-blog`,
`editorial-ledger`, `midnight-zine`, `sunlit-notes` and `docs-basic`.

`pip install website-generator` installs this package, so `theme.name:
minimal-blog` works without copying any theme into your project. A folder
`themes/<name>/` in your project still wins over a bundled theme of the
same name, and `wg theme eject` copies single files into `site-theme/`.

Other packages can ship themes too: register a callable that returns a
folder of themes under the `wg.themes` entry-point group.
