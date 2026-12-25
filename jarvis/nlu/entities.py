"""Phase 11D.2: Configurable entity and alias registry with exact -> alias -> fuzzy resolution."""

from difflib import SequenceMatcher, get_close_matches
import json
from pathlib import Path
import re
from typing import Callable

from .schema import EntityMatch

_ALIASES_PATH = Path(__file__).with_name('aliases.json')
_URL_RE = re.compile(r'^(?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/[^\s]*)?$', re.I)
_SHORTCUT_RE = re.compile(r'^(?:ctrl|control|alt|shift|win)(?:[\s+]+[a-z0-9]+)+$', re.I)


def _norm_key(text: str) -> str:
    return ' '.join(text.casefold().split()).strip(' .!?।')


class EntityRegistry:
    """Resolves apps, websites, URLs, folders, files, shortcuts, and GUI controls."""

    def __init__(
        self,
        aliases_path: Path | None = None,
        catalog_provider: Callable[[], tuple] | None = None,
    ):
        path = aliases_path or _ALIASES_PATH
        data = json.loads(path.read_text(encoding='utf-8'))
        self._apps_cfg: dict = data.get('applications', {})
        self._websites_cfg: dict = data.get('websites', {})
        self._folders_cfg: dict = data.get('folders', {})
        self._shortcuts_cfg: dict = data.get('shortcuts', {})
        self._catalog_provider = catalog_provider

        # Precompute normalized alias lookup tables.
        self._app_aliases: dict[str, str] = {}
        for display_key, info in self._apps_cfg.items():
            self._app_aliases[_norm_key(display_key)] = display_key
            self._app_aliases[_norm_key(info['display_name'])] = display_key
            for alias in info.get('aliases', ()):
                self._app_aliases[_norm_key(alias)] = display_key

        self._website_aliases: dict[str, str] = {}
        for site_key, info in self._websites_cfg.items():
            self._website_aliases[_norm_key(site_key)] = site_key
            self._website_aliases[_norm_key(info['display_name'])] = site_key
            for alias in info.get('aliases', ()):
                self._website_aliases[_norm_key(alias)] = site_key

        self._folder_aliases: dict[str, str] = {}
        for folder_key, info in self._folders_cfg.items():
            self._folder_aliases[_norm_key(folder_key)] = folder_key
            self._folder_aliases[_norm_key(info['display_name'])] = folder_key
            for alias in info.get('aliases', ()):
                self._folder_aliases[_norm_key(alias)] = folder_key

        self._shortcut_aliases: dict[str, str] = {}
        for canonical_sc, variants in self._shortcuts_cfg.items():
            self._shortcut_aliases[_norm_key(canonical_sc)] = canonical_sc
            for var in variants:
                self._shortcut_aliases[_norm_key(var)] = canonical_sc

    def installed_apps(self) -> tuple:
        if self._catalog_provider is not None:
            return tuple(self._catalog_provider())
        try:
            from jarvis.app_catalog import catalog
            return tuple(catalog())
        except Exception:
            return ()

    def _installed_map(self) -> dict[str, list]:
        mapping: dict[str, list] = {}
        for app in self.installed_apps():
            mapping.setdefault(_norm_key(app.name), []).append(app)
        return mapping

    def suggest_installed_apps(self, query: str, limit: int = 4) -> tuple[str, ...]:
        installed = self.installed_apps()
        if not installed:
            return ()
        names = sorted({a.name for a in installed}, key=str.casefold)
        lower_to_name = {_norm_key(n): n for n in names}
        matches = get_close_matches(_norm_key(query), list(lower_to_name.keys()), n=limit, cutoff=0.5)
        return tuple(lower_to_name[m] for m in matches)

    def resolve_application(self, raw: str) -> EntityMatch:
        """Resolve application: 1. exact installed -> 2. configured alias -> 3. fuzzy -> verify installation."""
        q = _norm_key(raw)
        q = re.sub(r'^(?:the|my|an?)\s+', '', q)
        q = re.sub(r'\s+(?:application|app)$', '', q).strip()
        if not q:
            return EntityMatch('application', raw, '', raw, 'none', 0.0, False)

        installed_map = self._installed_map()
        installed_keys = list(installed_map.keys())

        # 1. Exact match in installed catalog
        if q in installed_map:
            app_obj = installed_map[q][0]
            cfg = self._apps_cfg.get(q)
            canonical = cfg['canonical_id'] if cfg else q.replace(' ', '_')
            return EntityMatch('application', app_obj.name, canonical, raw, 'exact', 1.0, True)

        # 2. Configured alias
        if q in self._app_aliases:
            target_key = self._app_aliases[q]
            cfg = self._apps_cfg[target_key]
            display = cfg['display_name']
            canonical = cfg['canonical_id']
            # Verify installation in catalog (never assume installed just because alias exists)
            is_installed = target_key in installed_map or any(
                set(target_key.split()) <= set(ik.split()) for ik in installed_keys
            )
            if not is_installed and installed_keys:
                # Check if catalog has a close/matching display name
                matched = [installed_map[ik][0].name for ik in installed_keys if target_key in ik]
                is_installed = bool(matched)
            return EntityMatch('application', display, canonical, raw, 'alias', 0.96, is_installed if installed_keys else None)

        # 3. Token-subset match on installed apps
        q_tokens = set(q.split())
        token_hits = [installed_map[ik][0].name for ik in installed_keys if q_tokens <= set(ik.split())]
        unique_hits = tuple(dict.fromkeys(token_hits))
        if len(unique_hits) == 1:
            hit = unique_hits[0]
            return EntityMatch('application', hit, _norm_key(hit).replace(' ', '_'), raw, 'exact', 0.93, True)
        if len(unique_hits) > 1:
            return EntityMatch('application', raw, '', raw, 'fuzzy', 0.65, True, candidates=unique_hits[:6])

        # 4. Fuzzy match against configured aliases + installed apps
        all_candidates: dict[str, tuple[str, str, bool]] = {}
        for alias_k, target_key in self._app_aliases.items():
            cfg = self._apps_cfg[target_key]
            is_inst = target_key in installed_map or any(target_key in ik for ik in installed_keys)
            all_candidates[alias_k] = (cfg['display_name'], cfg['canonical_id'], is_inst if installed_keys else False)
        for ik, apps_list in installed_map.items():
            all_candidates.setdefault(ik, (apps_list[0].name, ik.replace(' ', '_'), True))

        scored: list[tuple[float, str, str, bool]] = []
        seen_displays: set[str] = set()
        for cand_k, (display, canonical, is_inst) in all_candidates.items():
            ratio = SequenceMatcher(None, q, cand_k).ratio()
            if ratio >= 0.72:
                scored.append((ratio, display, canonical, is_inst))
        scored.sort(key=lambda item: item[0], reverse=True)

        deduped: list[tuple[float, str, str, bool]] = []
        for item in scored:
            if item[1] not in seen_displays:
                seen_displays.add(item[1])
                deduped.append(item)

        if deduped:
            best_score, best_display, best_canonical, best_inst = deduped[0]
            # Ambiguity check if runner-up is very close
            if len(deduped) > 1 and (best_score - deduped[1][0]) < 0.06:
                return EntityMatch(
                    'application',
                    raw,
                    '',
                    raw,
                    'fuzzy',
                    best_score,
                    None,
                    candidates=tuple(d[1] for d in deduped[:4]),
                )
            return EntityMatch('application', best_display, best_canonical, raw, 'fuzzy', best_score, best_inst)

        suggestions = self.suggest_installed_apps(raw)
        return EntityMatch('application', raw, '', raw, 'none', 0.0, False, candidates=suggestions)

    def resolve_website(self, raw: str) -> EntityMatch | None:
        q = _norm_key(raw)
        if not q:
            return None
        if q in self._website_aliases:
            site_key = self._website_aliases[q]
            info = self._websites_cfg[site_key]
            res_kind = 'exact' if q == site_key else 'alias'
            return EntityMatch('website', info['display_name'], info['canonical_id'], raw, res_kind, 0.98 if res_kind == 'exact' else 0.95)
        if _URL_RE.match(q):
            url = raw.strip()
            if not url.lower().startswith(('http://', 'https://')):
                url = 'https://' + url
            return EntityMatch('url', url, url, raw, 'exact', 0.99)
        close = get_close_matches(q, list(self._website_aliases.keys()), n=1, cutoff=0.78)
        if close:
            site_key = self._website_aliases[close[0]]
            info = self._websites_cfg[site_key]
            score = SequenceMatcher(None, q, close[0]).ratio()
            return EntityMatch('website', info['display_name'], info['canonical_id'], raw, 'fuzzy', score)
        return None

    def website_url(self, canonical_id: str, query: str | None = None) -> str | None:
        for info in self._websites_cfg.values():
            if info['canonical_id'] == canonical_id:
                if query and 'search_url' in info:
                    from urllib.parse import quote_plus
                    return info['search_url'].format(query=quote_plus(query))
                return info['url']
        return None

    def resolve_folder(self, raw: str) -> EntityMatch | None:
        q = _norm_key(raw)
        if q in self._folder_aliases:
            key = self._folder_aliases[q]
            info = self._folders_cfg[key]
            res = 'exact' if q == key else 'alias'
            return EntityMatch('folder', info['display_name'], info['canonical_id'], raw, res, 0.97)
        return None

    def resolve_shortcut(self, raw: str) -> EntityMatch | None:
        q = _norm_key(raw)
        if q in self._shortcut_aliases:
            sc = self._shortcut_aliases[q]
            return EntityMatch('shortcut', sc, sc, raw, 'alias' if q != sc else 'exact', 0.97)
        if _SHORTCUT_RE.match(q):
            parts = [p.strip().lower() for p in re.split(r'[\s+]+', q) if p.strip()]
            parts = ['ctrl' if p == 'control' else p for p in parts]
            sc = '+'.join(parts)
            return EntityMatch('shortcut', sc, sc, raw, 'exact', 0.92)
        return None


_DEFAULT_REGISTRY: EntityRegistry | None = None


def get_default_registry() -> EntityRegistry:
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        _DEFAULT_REGISTRY = EntityRegistry()
    return _DEFAULT_REGISTRY
