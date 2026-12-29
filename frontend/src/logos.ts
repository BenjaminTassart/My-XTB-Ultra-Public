// Ces correspondances ne concernent que l'image. Le symbole boursier complet
// reste indispensable pour le cours, les opérations et les alertes.
const artwork = new Map([
  ['TTE.PA', 'TTE'], ['SHEL.L', 'SHEL'], ['AIR.PA', 'EADSY'],
  ['RMS.PA', 'HESAY'], ['SIE.DE', 'SIEGY'],
  // Plusieurs fonds parisiens ont une image absente ou portent encore leur ancienne marque.
  ...['C40', 'C50', 'CAC', 'CACC', 'CW8', 'DCAM', 'GPEA', 'MLUX', 'OBLI', 'P500H',
    'PAASI', 'PAEEM', 'PAEJ', 'PALAT', 'PANX', 'PCEU', 'PDJE', 'PE500', 'PEMS', 'PINR',
    'PMEH', 'PNAS', 'PSP5', 'PSPS', 'PTPXE', 'PTPXH', 'PUST', 'USVE', 'WAT', 'WLD']
    .map((code): [string, string] => [code + '.PA', 'AMDUF']),
  ...['APEA', 'EPEA', 'IWDS', 'MPEA', 'NPEA', 'SPEA', 'WPEH'].map((code): [string, string] => [code + '.PA', 'WPEA.PA']),
  ['E40.PA', 'BNP.PA'], ['ESE.PA', 'BNP.PA'],
])

// Marques blanches sur fond transparent, y compris en thème clair.
const whiteMarks = new Set(['ABBV', 'AMZN', 'BA', 'CAT', 'DIS', 'IBM', 'LMT', 'MCD', 'NKE', 'QQQ', 'UNH', 'V'])

export function companyLogo(symbol: string) {
  const ticker = typeof symbol === 'string' ? symbol.trim().toUpperCase() : ''
  const valid = ticker.length <= 15 && /^[A-Z0-9]+(?:[.-][A-Z0-9]+)*$/.test(ticker)
  const image = artwork.get(ticker) || ticker
  return {
    initials: ticker.match(/[A-Z0-9]{1,2}/)?.[0] || '?',
    src: valid ? 'https://images.financialmodelingprep.com/symbol/' + image + '.png' : null,
    dark: whiteMarks.has(image),
  }
}
