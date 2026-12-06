# Pipeline scripts

All executable tooling on this branch is safe Rust run through `rust-script`.
Each script embeds pinned Cargo dependency requirements and keeps downloaded or
diagnostic data below the gitignored `.cache/` directory.

`extract_catalog_ids.rs` removes plaintext presentation names from DeepScry's
append-only numeric catalog while retaining the numeric ID, Scryfall Oracle
UUID, and a one-way name digest needed to validate aliases. From one parse of
that catalog it writes two title-free tables: `catalog_ids.tsv` (one row per
card) and `catalog_face_ids.tsv` (one row per single-face spelling of a
multi-face card, so a caller holding only "A" can find the card whose registry
spelling is "A // B"). The face index reproduces the derivation rules in
DeepScry's `src/engine/src/card_catalog.rs`: a full card spelling owns its
name, and a face two different cards share is written as `ambiguous` and
refused rather than resolved to one of them. Neither table is packed into the
cardset tarball, so the face table changes no cardset content id.

`generate_uuid_trie.rs` owns Oracle-identity mapping, structured Forge-script
sanitization, and numeric-trie generation.

`extract_card_skin.rs` streams the same cached Scryfall snapshot and joins it
to `catalog_ids.tsv`, producing a numeric-ID keyed JSON table of presentation
titles and Oracle text. Its default output is
`.cache/card-skins/default.json`, below the repository's gitignored cache.
This generated table contains third-party expression and must never be added to
the mirror or to a consuming repository. A consumer may point `--output` at
another explicitly ignored local path.

`check_corpus_ip.py` invokes the independent card-compiler checkout pinned by
`.card-compiler-revision`, using its shared scanner and reviewed allowlist.
Set `CARD_COMPILER_DIR` to that checkout. The check scans staged/tracked
`cards/` and `tokens/`, refuses empty or failed scans, and rejects every IP
finding. Expected presentation skins and fetched inputs are outside this scope.
The mirror no longer carries a scanner or policy copy.

`summarize_reports.py` prints the nightly reports to the public job log as an
allowlisted aggregate only: counts, flags, list lengths and checked enum values.
The full reports can hold the text the IP gate withholds, so no string read from
them is printed; they stay on the runner and are never uploaded (the repository
uses no GitHub Actions artifact or cache storage). `test_summarize_reports.py`
proves a rejected report's match text never reaches the output.

## Skin-format producers (the ratified SS0-SS5 package)

The card-skin format package ratified in DeepScry issue ds-5432 (normative
text: `docs/CARD_SKIN_FORMATS.md` in the DeepScry repository) is produced by
five scripts sharing `lib/cas.rs` — canonical JSON (RFC 8785), IPFS-compatible
content ids (CIDv1 / sha2-256 / raw / single block / base32), the
deterministic strict-ustar tarball writer, and `{cid, size, hints[]}` content
references. `lib/cas.rs` is pinned by known-answer tests to the same vectors
as DeepScry core's `src/core/src/cas/`; a change to either copy must update
both. Placement note: per the OD-3 ruling (card-compiler is the factory and
this repository becomes data-only) these producers and the shared lib are
slated to migrate into the card-compiler repository; they live here in the
interim so the pipeline stays runnable next to its data.

`pack_cardset.rs` packs `cards/` + `tokens/` plus a generated, deliberately
anonymous `manifest.json` into the deterministic cardset tarball
(`.cache/cas/cardset.tar`) and prints its CID. `catalog_ids.tsv` is
deliberately NOT in the tarball: a cardset carries no oracle ids, titles, or
other worldly identity.

`generate_title_catalog.rs` emits the dense presentation title table
(`presentation/title_catalog.tsv`) from the Scryfall snapshot joined by
Oracle id plus the frozen token-genesis source ordered by
`lib/token_genesis.rs` — the face-aware emitter preserved at
`archive/ip-clean-title-catalog-emitter`, now ported onto main's unified
`lib/scryfall_bulk.rs`. Its `--verify` mode re-checks an existing table.
Regenerating the committed table requires pointing `--catalog` at the
identity-assigning DeepScry catalog (this repository's own `catalog_ids.tsv`,
the default, carries no `metadata:` header field and is rejected):

```sh
rust-script scripts/generate_title_catalog.rs \
  --catalog <DeepScry>/src/engine/assets/card_catalog.tsv \
  --token-source <historical-named-token-source>/tokenscripts
```

`generate_body_catalog.rs` emits the sparse SS4 presentation body table
(`presentation/body_catalog.tsv`) from the same unified DeepScry catalog.
Card bodies come from Scryfall Oracle text joined by Oracle id. Token bodies
come from the historical named token scripts in the frozen order supplied by
`lib/token_genesis.rs`; blank Oracle fields are omitted, as SS4 permits. The
producer preserves a multi-face definition's face order in one cell, with one
blank line between face bodies, then applies SS4's `\\n`, `\\t`, and `\\\\`
escapes. It fails on missing Oracle identities, conflicting highest-precedence
Scryfall bodies, a changed token genesis block, and stale catalog stamps.

```sh
rust-script scripts/generate_body_catalog.rs \
  --catalog <DeepScry>/src/engine/assets/card_catalog.tsv \
  --token-source <historical-named-token-source>/tokenscripts

rust-script scripts/generate_body_catalog.rs \
  --catalog <DeepScry>/src/engine/assets/card_catalog.tsv \
  --verify presentation/body_catalog.tsv
```

For an append-only update, also supply `--previous <published-body-table>`
and `--previous-catalog <the-exact-prior-DeepScry-catalog>`, plus the token
ledger when appending tokens. The producer checks that prior catalog against
the body table stamp and freezes its entire identity range, including omitted
bodies. The sparse `cards=` row count is not an identity boundary.

`make_artpack.rs` emits the `kind=uuid-scheme` artpack table
(`presentation/artpack_scryfall_uuid.tsv`): one Scryfall printing UUID per
catalog id; clients compute image URLs with the `layout=scryfall-cdn-v1`
function declared in its header. Printing selection prefers non-art-series,
real-image, non-digital, English printings, then the oldest release, then
the smallest UUID — fully deterministic. Token rows have no Oracle identity,
so they are resolved only when `--token-ledger token_ids.tsv` and
`--editions <forge>/forge-gui/res/editions` are both given: each upstream
edition's `[tokens]` section maps a token script stem (whose SHA-256 names the
token id in the ledger) to a collector number, which names a Scryfall
`token`/`double_faced_token` printing in the edition's `t<code>` (else
`<code>`) set. The editions are input only; nothing titled is written. Tokens
no edition names, or whose printing has no image, are reported and omitted.
Regenerate incrementally so every published row is carried verbatim:

```sh
rust-script scripts/make_artpack.rs \
  --catalog <DeepScry>/src/engine/assets/card_catalog.tsv \
  --catalog-identity "$(sha256sum <DeepScry>/src/engine/assets/card_catalog.tsv | cut -c1-64)" \
  --previous presentation/artpack_scryfall_uuid.tsv \
  --token-ledger token_ids.tsv \
  --editions <forge>/forge-gui/res/editions
```

Then commit the table and re-mint `presentation/skins/wotc.skin.json` (step 5
of `nightly_sync.sh`) in a second commit, so its artpack hint names the commit
that holds the new table.

`make_provenance.rs` emits the dense id-to-oracle_id provenance table
(`presentation/provenance_oracle_ids.tsv`) for the dense Scryfall-backed card
prefix of DeepScry's unified catalog. Token rows are validated and omitted
because they have no Scryfall Oracle identity. It is a skin-side artifact
(worldly identity), never part of a cardset. Both table producers require the
exact SHA-256 of their supplied identity catalog and reject stale stamps;
`--verify <table>` regenerates in memory and requires byte equality.

`make_skin_manifest.rs` assembles the skin manifest — canonical JSON binding
the cardset, titles, and optional bodies/artpack/provenance references, each
`{cid, size, hints[]}` with hint URLs inside the hash — and prints the
manifest's own CID, which names the whole skin. It requires every supplied
table to carry the requested `catalog_identity`; `--verify <manifest>`
recomputes every CID, size, and canonical JSON byte from the artifacts and
hints.

`make_wotc_test_skin.rs` builds the local-only human-test variant of the
committed WotC skin. It verifies that the source manifest's title/body content
references match the supplied tables, prefixes every title face and body with
`TEST `, restamps both table checksums, and emits a complete canonical skin
manifest. Cardset, artpack, and provenance references remain byte-for-byte
the WotC skin's; the generated title/body references use zero hints because a
local preloader supplies those bytes by CID. Zero hints are complete SS0.3
content references, not missing identity.

```sh
rust-script scripts/make_wotc_test_skin.rs
rust-script scripts/make_wotc_test_skin.rs --verify
```

Both commands use `.cache/generated-skins/wotc-test/`, which is ignored and
must remain local. The directory contains `wotc-test.skin.json` plus the title
and body tables it references. This producer intentionally has no DeepScry
dependency so it can move with the other producers into card-compiler under
DeepScry issue ds-5444; it lives beside the source data only until that move.

`extract_card_skin.rs` predates the ratified package; its combined
titles+Oracle-text JSON remains a local-only cache artifact. Durable skin
artifacts are the TSV/manifest family above.
