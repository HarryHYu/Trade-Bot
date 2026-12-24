export const meta = {
  name: 'check-picks',
  description: 'For each picked idea: one deep check in the original documents and one sceptic who tries to break it, side by side',
  phases: [{ title: 'Check', detail: 'deep check and sceptic for each pick' }],
}
const B = '/home/user/trade-bot/scripts/desk'
const S = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['trade', 'wait for a trigger', 'drop'] },
    why: { type: 'string', description: 'three to six plain sentences' },
    facts: { type: 'array', maxItems: 10, items: { type: 'object', properties: { claim: { type: 'string' }, status: { type: 'string', enum: ['true', 'false', 'cannot be verified'] }, quote: { type: 'string', description: 'the words in the document' }, url: { type: 'string' } }, required: ['claim', 'status', 'quote', 'url'] } },
    first_public: { type: 'string', description: 'the earliest moment the core news was public anywhere, with the link: look for an earlier press release or article than the filing' },
    move_since: { type: 'string' },
    size: { type: 'string', description: 'the effect in dollars and in percent of market value, with the calculation' },
    probability: { type: 'number', description: 'chance that it beats the index clearly in the stated direction within the time' },
    expected_move_pct: { type: 'number' },
    sessions: { type: 'number' },
    worst_entry_price: { type: 'number', description: 'in the stock\'s own currency; beyond this it is not worth it any more' },
    stop_pct: { type: 'number' },
    next_event: { type: 'string' },
    ends_the_idea: { type: 'array', items: { type: 'string' }, maxItems: 5 },
    strongest_counter: { type: 'string' },
    similar_cases: { type: 'string', description: 'past cases of the same kind and what the stock did in the next ten sessions, only if you really looked them up' },
    unverified: { type: 'array', items: { type: 'string' }, maxItems: 8 },
  },
  required: ['verdict', 'why', 'facts', 'first_public', 'move_since', 'size', 'probability', 'expected_move_pct', 'sessions', 'worst_entry_price', 'stop_pct', 'next_event', 'ends_the_idea', 'strongest_counter', 'similar_cases', 'unverified'],
}
const intro = p => `Read ${B}/BRIEF.md completely first and follow it (tools, clock, what counts).

The idea under examination: ${p.direction.toUpperCase()} ${p.ticker}.
What the scout says: ${p.driver}
How it reaches the stock: ${p.link}
Source named: ${p.source_url}
What to settle in particular: ${p.questions}
`
const deep = p => intro(p) + `
You do the DEEP CHECK. Open every original document yourself (filing with its exhibits, latest quarterly report, press release, court or agency page). Verify each claim word for word. Find the first moment the news was public anywhere; measure the move since then and in the days before. Work out the size in dollars against market value. Look for what the market already expects (guidance, analysts, earlier statements by the company). Look up two to five similar past cases if you can and what those stocks did in the next ten sessions. Then give an honest plan: chance, move, worst entry price, stop, next dated event, what would prove it wrong. If it does not hold, say drop.`
const sceptic = p => intro(p) + `
You are the SCEPTIC. Your job is to break this idea before it costs money. Assume it is wrong and look for the proof: old news dressed up as new, already in the price, wrong company or wrong size, a condition in the documents that the scout overlooked, an offsetting fact (cash raised, hedge, insurance, buyer waiting, short squeeze, takeover interest, high borrowing cost, a crowded trade), a date that is wrong, thin holiday trading. Open the original documents yourself. If after an honest effort it still stands, say so and say how strongly. A verdict of "trade" from you should mean you would put your own money on it.`
phase('Check')
const out = await parallel(args.picks.flatMap(p => [
  () => agent(deep(p), { label: `check:${p.ticker}`, phase: 'Check', schema: S }).then(r => ({ ticker: p.ticker, role: 'deep', ...r }), e => ({ ticker: p.ticker, role: 'deep', error: String(e) })),
  () => agent(sceptic(p), { label: `sceptic:${p.ticker}`, phase: 'Check', schema: S }).then(r => ({ ticker: p.ticker, role: 'sceptic', ...r }), e => ({ ticker: p.ticker, role: 'sceptic', error: String(e) })),
]))
return out
