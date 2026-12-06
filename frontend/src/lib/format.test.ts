import { formatCompact, formatKpi, formatNumber, formatPeriod, formatPeriodShort, percent } from './format'

describe('format', () => {
  it('formats numbers without a currency symbol', () => {
    expect(formatNumber(89042)).toBe('89,042')
    expect(formatNumber(12.5)).toBe('12.50')
  })
  it('compacts large values for axes', () => {
    expect(formatCompact(7254)).toBe('7,254')
    expect(formatCompact(25000)).toBe('25k')
    expect(formatCompact(2_500_000)).toBe('2.5M')
  })
  it('formats periods', () => {
    expect(formatPeriod('2023-06')).toBe('Jun 2023')
    expect(formatPeriod('2023-06-14')).toBe('14 Jun 2023')
    expect(formatPeriod('Monday')).toBe('Monday')
    expect(formatPeriod('2023-13')).toBe('2023-13')
    expect(formatPeriodShort('2023-01')).toBe('Jan 23')
    expect(formatPeriodShort('2023-06')).toBe('Jun')
  })
  it('passes text KPIs through', () => {
    expect(formatKpi('Jan 2023 to Dec 2023', 'text')).toBe('Jan 2023 to Dec 2023')
    expect(formatKpi(89042, 'money')).toBe('89,042')
  })
  it('guards division by zero', () => {
    expect(percent(5, 0)).toBe(0)
    expect(percent(1, 4)).toBe(25)
  })
})
