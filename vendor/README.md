# Vendored D2R pricing dependencies

This directory contains the runtime subset copied from the local source
project used by the desktop application:

- `d2rprice/`: catalog, parsing, fetching, and DD373 channel modules.
- `d2rprice_data/final_items_v3.json`: unique-item database.
- `d2rprice_data/samples/`: local historical listings used for diagnostics.

The vendored snapshot was taken on 2026-11-28 so installed builds do not
depend on an external `E:\DSH\d2r-price` checkout at runtime.
