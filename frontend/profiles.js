/* SOCMINT Toys: the profile sources (Linktree, Medium, DEV, Lichess, Chess.com, Duolingo).
   Their tools all print the shared shape from backend/app/tools/_profile.py, so one renderer
   draws all six. Loaded after platforms.js and before app.js. */
(function () {
  'use strict';
  const SOC = window.SOC;
  const { fmt } = Charts;
  const { hourSeries, daySeries } = SOC;
  const has = SOC.has;
  const isoDate = s => { if (!s) return '—'; const d = new Date(s); return isNaN(d) ? s : d.toLocaleDateString(I18N.locale); };
  const kv = (title, rows) => ({ title, kind: 'kv', rows: rows.filter(r => has(r[1]) && r[1] !== '—') });
  const list = (title, items, note) => ({ title, kind: 'list', items: items.filter(Boolean), note });
  const table = (title, cols, rows, note) => ({ title, kind: 'table', cols, rows, note });
  const L = (text, href, tag) => ({ text, href, tag });
  const val = v => typeof v === 'number' ? fmt(v) : String(v);
  const FLAG = c => (c && /^[A-Za-z]{2}$/.test(c)) ? String.fromCodePoint(...[...c.toUpperCase()].map(ch => 127397 + ch.charCodeAt(0))) + ' ' + c.toUpperCase() : c;

  function make(id, name, mark, desc, examples, placeholder, guide) {
    return {
      id, name, mark, desc, examples, placeholder, max: 10, guide, isNew: true,
      header: d => ({ avatar: d.avatar, title: d.display_name || d.username, handle: '@' + d.username, url: d.profile_url, bio: d.bio,
        badges: [d.verified && { t: id === 'duolingo' ? 'Super / Plus' : t('Doğrulanmış'), c: 'accent' }, d.country && { t: FLAG(d.country) }, d.location && { t: d.location }].filter(Boolean) }),
      kpis: d => [...(d.stats || []).slice(0, 6).map(s => ({ k: s.k, v: val(s.v) })),
        d.created_at && { k: 'Created', v: isoDate(d.created_at) }, d.last_seen && { k: 'Last activity', v: isoDate(d.last_seen) }].filter(Boolean).slice(0, 8),
      charts: d => [
        d.chart && (d.chart.data || []).length ? { title: d.chart.title, type: 'hbar', data: d.chart.data } : null,
        has(d.hours) ? { title: 'Activity by hour', sub: 'UTC', type: 'bar', data: hourSeries(d.hours), xName: t('Saat||hour') } : null,
        has(d.days) ? { title: 'Activity by day', type: 'bar', data: daySeries(d.days) } : null,
        (d.opponents || []).length ? { title: 'Most frequent opponents', type: 'hbar', data: d.opponents.map(o => ({ label: '@' + o.username, value: o.count })), unit: 'games' } : null,
      ].filter(Boolean),
      findings: d => {
        const it = d.items || { rows: [] };
        return [
          kv(t('Profil'), [['Username', '@' + d.username], ['Name', d.display_name], ['Location', d.location], ['Country', FLAG(d.country)],
            ['Created', isoDate(d.created_at)], ['Last activity', isoDate(d.last_seen)], ...(d.stats || []).map(s => [s.k, val(s.v)]), ['Profile', d.profile_url],
            d.lookup && d.lookup.by === 'email' ? ['Looked up by', 'e-mail ' + d.lookup.value] : null].filter(Boolean)),
          d.bio ? list('Bio', [{ text: d.bio }]) : null,
          (d.socials || []).length ? list('Linked accounts', d.socials.map(s => L('@' + s.handle, s.url, s.platform)), 'Accounts the profile itself links to; each can be scanned from the graph.') : null,
          (d.emails || []).length ? list(t('E-posta'), d.emails.map(e => L(e, 'mailto:' + e, 'e-mail'))) : null,
          (d.links || []).length ? list('Links', d.links.slice(0, 60).map(l => L(l.title || l.url, l.url))) : null,
          (d.domains || []).length ? list('Domains', d.domains.map(x => L(x, 'https://' + x))) : null,
          it.rows.length ? table(it.title, it.cols, it.rows.map(r => [r.url ? { href: r.url, text: r.title } : r.title, isoDate(r.date), r.meta || '—'].slice(0, it.cols.length))) : null,
          (d.opponents || []).length ? table('Frequent opponents', ['Player', 'Games'], d.opponents.map(o => ['@' + o.username, fmt(o.count)])) : null,
        ].filter(Boolean);
      },
    };
  }

  const P = {
    linktree: make('linktree', 'Linktree', 'LT', 'Link-in-bio page: every account and site the person chose to list, page age, country and time zone. No key needed.',
      ['selenagomez', 'https://linktr.ee/selenagomez'], 'Linktree name or linktr.ee URL', {
        accepts: [['selenagomez', 'Linktree name'], ['https://linktr.ee/selenagomez', 'Page URL']],
        outputs: ['Social accounts from the icon row, ready to scan in their own modules', 'Every link on the page and the sites they point to', 'Page creation and last update, country, time zone'],
        notes: ['A link-in-bio page is written by the account owner, so the accounts on it are strong identity links.'] }),
    medium: make('medium', 'Medium', 'MD', 'Author feed: real name, latest articles, tags, publishing hours and links found in the articles. No key needed.',
      ['ev', 'https://medium.com/@ev'], 'Medium name, @name or profile URL', {
        accepts: [['ev', 'Medium name'], ['@ev', 'With @'], ['https://medium.com/@ev', 'Profile URL']],
        outputs: ['Name and avatar', 'Latest articles with tags', 'Publishing hours and days (UTC)', 'E-mails, accounts and sites mentioned in the articles'],
        notes: ['Medium’s public feed holds the latest 10 articles.'] }),
    devto: make('devto', 'DEV', 'DV', 'DEV (dev.to) profile: linked GitHub and X accounts, website, location, articles, tags and engagement. No key needed.',
      ['ben', 'https://dev.to/ben'], 'DEV name or dev.to URL', {
        accepts: [['ben', 'DEV name'], ['https://dev.to/ben', 'Profile URL']],
        outputs: ['GitHub and X accounts the user connected', 'Website, location, join date', 'Articles, tags, reactions and comments', 'Publishing hours'],
        notes: ['Connected accounts on DEV are verified by OAuth, so they are reliable links.'] }),
    lichess: make('lichess', 'Lichess', 'LI', 'Chess profile: self-written name, bio, links and flag, account age, last seen, ratings and recent opponents. No key needed.',
      ['DrNykterstein', 'https://lichess.org/@/DrNykterstein'], 'Lichess name or profile URL', {
        accepts: [['DrNykterstein', 'Lichess name'], ['https://lichess.org/@/DrNykterstein', 'Profile URL']],
        outputs: ['Name, bio, links and flag the player wrote', 'Created and last seen', 'Ratings by time control, play time', 'Last 30 games and frequent opponents', 'Playing hours (UTC)'],
        notes: ['Playing hours often show the player’s time zone.'] }),
    chesscom: make('chesscom', 'Chess.com', 'CC', 'Chess.com player: name, country, location, join date, last online, streaming links, ratings and recent opponents. No key needed.',
      ['hikaru', 'https://www.chess.com/member/hikaru'], 'Chess.com name or member URL', {
        accepts: [['hikaru', 'Chess.com name'], ['https://www.chess.com/member/hikaru', 'Member URL']],
        outputs: ['Name, country, location, title', 'Joined and last online', 'Twitch / YouTube channels', 'Ratings, recent games, frequent opponents, playing hours'],
        notes: ['Uses Chess.com’s public API.'] }),
    duolingo: make('duolingo', 'Duolingo', 'DU', 'Language profile: name, courses, account creation, streak, XP and whether Facebook or Google are linked. Also finds a user by e-mail. No key needed.',
      ['luis', 'name@example.com'], 'Duolingo name or e-mail', {
        accepts: [['luis', 'Duolingo name'], ['name@example.com', 'E-mail: Duolingo’s own user search']],
        outputs: ['Display name and avatar', 'Languages being learned and XP', 'Account creation date and current streak', 'Whether Facebook / Google / a phone number are linked'],
        notes: ['The languages someone learns and the interface language are useful hints about where they live.'] }),
  };
  Object.assign(SOC.PLATFORMS, P);

  // groups: Linktree next to the identity sources, Medium / DEV with developer sites, a new hobbies group
  const grp = name => SOC.GROUPS.find(g => g[1].includes(name));
  grp('keybase')[1].unshift('linktree');
  grp('github')[1].push('devto', 'medium');
  SOC.GROUPS.splice(SOC.GROUPS.length - 1, 0, ['Games and learning', ['lichess', 'chesscom', 'duolingo']]);
  SOC.ORDER.length = 0;
  SOC.GROUPS.forEach(g => SOC.ORDER.push(...g[1]));

  // pivots: double-click a node in the graph to scan it in the right module
  const orig = SOC.resolvePivots;
  SOC.resolvePivots = n => {
    const out = orig(n);
    const id = n.id || '', lbl = String(n.label || '').replace(/^@/, '');
    const add = (p, raw) => { if (raw && !out.some(o => o.platform === p && o.raw === raw)) out.push({ platform: p, raw, label: `${P[p].name}: ${raw}` }); };
    const m = id.match(/^[up]_(linktree|medium|devto|lichess|chesscom|duolingo)_/);
    if (m) add(m[1], id.startsWith('p_') ? (n.meta || {}).Username || lbl : lbl);
    if (/^e_/.test(id)) add('duolingo', String(n.label));
    return out;
  };
  SOC.resolvePivot = n => SOC.resolvePivots(n)[0] || null;
})();
