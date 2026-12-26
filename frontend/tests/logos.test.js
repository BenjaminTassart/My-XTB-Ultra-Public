import assert from 'node:assert/strict'
import test from 'node:test'
import { companyLogo } from '../src/logos.js'

const base = 'https://images.financialmodelingprep.com/symbol/'

test('le logo conserve la place de cotation et la classe du titre', () => {
  for (const ticker of ['MC.PA', 'SAN', 'SAN.PA', 'BRK-B', '7203.T']) {
    assert.equal(companyLogo(' ' + ticker.toLowerCase() + ' ').src, base + ticker + '.png')
  }
  assert.equal(companyLogo('RUI.PA').initials, 'RU')
  assert.equal(companyLogo('O').initials, 'O')
})

test('une image commune à plusieurs cotations ou fonds conserve les initiales du symbole affiché', () => {
  for (const ticker of ['CW8.PA', 'DCAM.PA', 'CAC.PA', 'PAEEM.PA', 'PNAS.PA']) {
    assert.equal(companyLogo(ticker).src, base + 'AMDUF.png')
    assert.equal(companyLogo(ticker).initials, ticker.slice(0, 2))
  }
  assert.equal(companyLogo('TTE.PA').src, base + 'TTE.png')
  assert.equal(companyLogo('SHEL.L').src, base + 'SHEL.png')
  assert.equal(companyLogo('NPEA.PA').src, base + 'WPEA.PA.png')
  assert.equal(companyLogo('SPEA.PA').initials, 'SP')
  assert.equal(companyLogo('ESE.PA').src, base + 'BNP.PA.png')
  assert.equal(companyLogo('ESE').src, base + 'ESE.png')
})

test('un logo blanc reste sur fond sombre même en thème clair', () => {
  assert.equal(companyLogo('amzn').dark, true)
  assert.equal(companyLogo('V').dark, true)
  assert.equal(companyLogo('MC.PA').dark, false)
})

test('aucune requête pour un symbole absent, invalide ou non boursier', () => {
  for (const value of [null, 123, '', '^FCHI', 'EURUSD=X', 'A'.repeat(16), 'A.', 'A..B',
    '../MSFT', 'A/B', 'A?key=1', 'A#B', 'https://example.org']) {
    assert.equal(companyLogo(value).src, null)
  }
  assert.equal(companyLogo(null).initials, '?')
})
