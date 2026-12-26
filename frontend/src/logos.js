// Ces correspondances ne concernent que l'image. Le symbole boursier complet
// reste indispensable pour le cours, les opérations et les alertes.
const artwork = new Map([
  ['TTE.PA', 'TTE'], ['SHEL.L', 'SHEL'], ['AIR.PA', 'EADSY'],
  ['RMS.PA', 'HESAY'], ['SIE.DE', 'SIEGY'],
  // Le catalogue présente ces fonds sous la marque Amundi.
  ['DCAM.PA', 'AMDUF'], ['CW8.PA', 'AMDUF'], ['CAC.PA', 'AMDUF'],
])

// Marques blanches sur fond transparent, y compris en thème clair.
const whiteMarks = new Set(['ABBV', 'AMZN', 'BA', 'CAT', 'DIS', 'IBM', 'LMT', 'MCD', 'NKE', 'QQQ', 'UNH', 'V'])

export function companyLogo(symbol) {
  const ticker = typeof symbol === 'string' ? symbol.trim().toUpperCase() : ''
  const valid = ticker.length <= 15 && /^[A-Z0-9]+(?:[.-][A-Z0-9]+)*$/.test(ticker)
  const image = artwork.get(ticker) || ticker
  return {
    initials: ticker.match(/[A-Z0-9]{1,2}/)?.[0] || '?',
    src: valid ? 'https://images.financialmodelingprep.com/symbol/' + image + '.png' : null,
    dark: whiteMarks.has(image),
  }
}
