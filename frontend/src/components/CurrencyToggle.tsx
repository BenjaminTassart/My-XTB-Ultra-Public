import React from 'react'
import { useDisplayCurrency } from '../currency.ts'
import { SegmentedControl } from './UI.tsx'

export default function CurrencyToggle() {
  const [currency, setCurrency] = useDisplayCurrency()
  return <SegmentedControl label="Devise d'affichage" className="currency" value={currency} onChange={setCurrency}
    options={[['EUR', <>€<span> Euro</span></>], ['USD', <>$<span> Dollar</span></>]]} />
}
