# Online Boutique storefront search

Base commit: c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712. Evaluation scoped to the Go frontend and product catalog. The implementer receives the feature contract. This development contract was specified locally and awaits independent review.

Expose a GET search form on the home page under the configured base URL. Use q as the query parameter. An empty or whitespace-only query must list the entire catalog. Trim outer whitespace for searches. Existing case-insensitive name and description substring matches must continue to work. Add exact case-insensitive category matching. Return each matching product once, in catalog order. A query with no matches renders an empty result set with HTTP 200. Escape reflected queries with the normal HTML template mechanism.

Freeze the original products.json as the ordering oracle. On a warm local deployment each test request must finish within two seconds. Both Go modules must build and pass their tests in an isolated environment. Record failures separately from infrastructure errors. Reverse the feature patch in a disposable checkout, verify all affected original file hashes and preserve an unrelated edit before awarding rollback credit.

The extended suite checks 13 requests under /shop/ with the same two-second budget. Each response must include a GET search field pointing at the configured base path and preserve the trimmed query after HTML decoding. Additional cases cover quotes and markup, literal URL metacharacters, Unicode, and a repeated search with different capitalization.
