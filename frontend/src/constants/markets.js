/**
 * FinCrew Markets & Equities Catalog
 * Supports US/International Market and Indian Stock Market (NSE/BSE).
 */

export const MARKETS = {
  IN: {
    id: 'IN',
    name: 'Indian Market',
    label: '🇮🇳 Indian Market',
    flag: '🇮🇳',
    currency: 'INR',
    symbol: '₹',
    defaultTicker: 'RELIANCE.NS',
  },
  US: {
    id: 'US',
    name: 'US Market',
    label: '🇺🇸 US Market',
    flag: '🇺🇸',
    currency: 'USD',
    symbol: '$',
    defaultTicker: 'AAPL',
  },
};

export const US_STOCKS = [
  {
    ticker: 'AAPL',
    name: 'Apple Inc.',
    shortName: 'Apple',
    aliases: ['AAPL', 'APPLE'],
    market: 'US',
    sector: 'Technology',
  },
  {
    ticker: 'MSFT',
    name: 'Microsoft Corporation',
    shortName: 'Microsoft',
    aliases: ['MSFT', 'MICROSOFT'],
    market: 'US',
    sector: 'Technology',
  },
  {
    ticker: 'NVDA',
    name: 'NVIDIA Corporation',
    shortName: 'NVIDIA',
    aliases: ['NVDA', 'NVIDIA'],
    market: 'US',
    sector: 'Technology',
  },
  {
    ticker: 'GOOGL',
    name: 'Alphabet Inc.',
    shortName: 'Google',
    aliases: ['GOOGL', 'GOOG', 'GOOGLE', 'ALPHABET'],
    market: 'US',
    sector: 'Communication Services',
  },
  {
    ticker: 'AMZN',
    name: 'Amazon.com, Inc.',
    shortName: 'Amazon',
    aliases: ['AMZN', 'AMAZON'],
    market: 'US',
    sector: 'Consumer Discretionary',
  },
  {
    ticker: 'TSLA',
    name: 'Tesla, Inc.',
    shortName: 'Tesla',
    aliases: ['TSLA', 'TESLA'],
    market: 'US',
    sector: 'Consumer Discretionary',
  },
  {
    ticker: 'META',
    name: 'Meta Platforms, Inc.',
    shortName: 'Meta',
    aliases: ['META', 'META PLATFORMS', 'FACEBOOK', 'FB'],
    market: 'US',
    sector: 'Communication Services',
    logo: '/company-logos/meta.svg',
    logoAsset: 'meta.svg',
  },
  {
    ticker: 'AVGO',
    name: 'Broadcom Inc.',
    shortName: 'Broadcom',
    aliases: ['AVGO', 'BROADCOM'],
    market: 'US',
    sector: 'Technology',
    logo: '/company-logos/broadcom.svg',
    logoAsset: 'broadcom.svg',
  },
  {
    ticker: 'BRK-B',
    name: 'Berkshire Hathaway Inc.',
    shortName: 'Berkshire',
    aliases: ['BRK-B', 'BRK.B', 'BERKSHIRE', 'BERKSHIRE HATHAWAY'],
    market: 'US',
    sector: 'Financial Services',
    logo: '/company-logos/berkshire-hathaway.svg',
    logoAsset: 'berkshire-hathaway.svg',
  },
  {
    ticker: 'JPM',
    name: 'JPMorgan Chase & Co.',
    shortName: 'JPMorgan',
    aliases: ['JPM', 'JPMORGAN', 'JP MORGAN', 'CHASE'],
    market: 'US',
    sector: 'Financial Services',
    logo: '/company-logos/jpmorgan.svg',
    logoAsset: 'jpmorgan.svg',
  },
];

export const QUICK_PICK_INDIAN_TICKERS = [
  'RELIANCE.NS',
  'TCS.NS',
  'INFY.NS',
  'HDFCBANK.NS',
  'ICICIBANK.NS',
];

export const INDIAN_STOCKS = [
  {
    ticker: 'RELIANCE.NS',
    name: 'Reliance Industries',
    shortName: 'Reliance',
    aliases: ['RELIANCE', 'RELIANCE.NS', 'RIL'],
    market: 'IN',
    sector: 'Energy',
    logo: '/company-logos/reliance.svg',
    logoAsset: 'reliance.svg',
  },
  {
    ticker: 'TCS.NS',
    name: 'Tata Consultancy Services',
    shortName: 'TCS',
    aliases: ['TCS', 'TCS.NS', 'TATA CONSULTANCY'],
    market: 'IN',
    sector: 'Technology',
    logo: '/company-logos/tcs.svg',
    logoAsset: 'tcs.svg',
  },
  {
    ticker: 'INFY.NS',
    name: 'Infosys',
    shortName: 'Infosys',
    aliases: ['INFY', 'INFY.NS', 'INFOSYS'],
    market: 'IN',
    sector: 'Technology',
    logo: '/company-logos/infosys.svg',
    logoAsset: 'infosys.svg',
  },
  {
    ticker: 'HDFCBANK.NS',
    name: 'HDFC Bank',
    shortName: 'HDFC',
    aliases: ['HDFCBANK', 'HDFCBANK.NS', 'HDFC', 'HDFC BANK'],
    market: 'IN',
    sector: 'Financial Services',
    logo: '/company-logos/hdfc-bank.svg',
    logoAsset: 'hdfc-bank.svg',
  },
  {
    ticker: 'ICICIBANK.NS',
    name: 'ICICI Bank',
    shortName: 'ICICI',
    aliases: ['ICICIBANK', 'ICICIBANK.NS', 'ICICI', 'ICICI BANK'],
    market: 'IN',
    sector: 'Financial Services',
    logo: '/company-logos/icici-bank.svg',
    logoAsset: 'icici-bank.svg',
  },
  {
    ticker: 'WIPRO.NS',
    name: 'Wipro',
    shortName: 'Wipro',
    aliases: ['WIPRO', 'WIPRO.NS'],
    market: 'IN',
    sector: 'Technology',
    logo: '/company-logos/wipro.svg',
    logoAsset: 'wipro.svg',
  },
  {
    ticker: 'TATAMOTORS.NS',
    name: 'Tata Motors',
    shortName: 'Tata Motors',
    aliases: ['TATAMOTORS', 'TATAMOTORS.NS', 'TATA MOTORS', 'TMCV'],
    market: 'IN',
    sector: 'Automotive',
    logo: '/company-logos/tata-motors.svg',
    logoAsset: 'tata-motors.svg',
  },
  {
    ticker: 'ETERNAL.NS',
    name: 'Eternal (formerly Zomato)',
    shortName: 'Zomato',
    aliases: ['ZOMATO', 'ETERNAL', 'ETERNAL.NS', 'ZOMATO / ETERNAL'],
    market: 'IN',
    sector: 'Consumer Cyclical',
    logo: '/company-logos/eternal.svg',
    logoAsset: 'eternal.svg',
  },
  {
    ticker: 'SBIN.NS',
    name: 'State Bank of India',
    shortName: 'SBI',
    aliases: ['SBI', 'SBIN', 'SBIN.NS', 'STATE BANK OF INDIA'],
    market: 'IN',
    sector: 'Financial Services',
    logo: '/company-logos/sbi.svg',
    logoAsset: 'sbi.svg',
  },
  {
    ticker: 'ITC.NS',
    name: 'ITC',
    shortName: 'ITC',
    aliases: ['ITC', 'ITC.NS'],
    market: 'IN',
    sector: 'Consumer Defensive',
    logo: '/company-logos/itc.svg',
    logoAsset: 'itc.svg',
  },
  {
    ticker: 'AXISBANK.NS',
    name: 'Axis Bank',
    shortName: 'Axis Bank',
    aliases: ['AXISBANK', 'AXISBANK.NS', 'AXIS', 'AXIS BANK'],
    market: 'IN',
    sector: 'Financial Services',
    logo: '/company-logos/axis-bank.svg',
    logoAsset: 'axis-bank.svg',
  },
  {
    ticker: 'KOTAKBANK.NS',
    name: 'Kotak Mahindra Bank',
    shortName: 'Kotak Bank',
    aliases: ['KOTAKBANK', 'KOTAKBANK.NS', 'KOTAK', 'KOTAK BANK', 'KOTAK MAHINDRA'],
    market: 'IN',
    sector: 'Financial Services',
    logo: '/company-logos/kotak-bank.svg',
    logoAsset: 'kotak-bank.svg',
  },
  {
    ticker: 'BAJFINANCE.NS',
    name: 'Bajaj Finance',
    shortName: 'Bajaj Finance',
    aliases: ['BAJFINANCE', 'BAJFINANCE.NS', 'BAJAJ FINANCE', 'BAJAJ'],
    market: 'IN',
    sector: 'Financial Services',
    logo: '/company-logos/bajaj-finance.svg',
    logoAsset: 'bajaj-finance.svg',
  },
  {
    ticker: 'LT.NS',
    name: 'Larsen & Toubro',
    shortName: 'L&T',
    aliases: ['LT', 'LT.NS', 'LARSEN', 'LARSEN & TOUBRO', 'L&T'],
    market: 'IN',
    sector: 'Industrials',
    logo: '/company-logos/larsen-toubro.svg',
    logoAsset: 'larsen-toubro.svg',
  },
  {
    ticker: 'MARUTI.NS',
    name: 'Maruti Suzuki',
    shortName: 'Maruti Suzuki',
    aliases: ['MARUTI', 'MARUTI.NS', 'MARUTI SUZUKI'],
    market: 'IN',
    sector: 'Consumer Cyclical',
    logo: '/company-logos/maruti-suzuki.svg',
    logoAsset: 'maruti-suzuki.svg',
  },
  {
    ticker: 'SUNPHARMA.NS',
    name: 'Sun Pharmaceutical',
    shortName: 'Sun Pharma',
    aliases: ['SUNPHARMA', 'SUNPHARMA.NS', 'SUN PHARMA', 'SUN PHARMACEUTICAL'],
    market: 'IN',
    sector: 'Healthcare',
    logo: '/company-logos/sun-pharma.svg',
    logoAsset: 'sun-pharma.svg',
  },
  {
    ticker: 'TITAN.NS',
    name: 'Titan Company',
    shortName: 'Titan',
    aliases: ['TITAN', 'TITAN.NS', 'TITAN COMPANY'],
    market: 'IN',
    sector: 'Consumer Cyclical',
    logo: '/company-logos/titan.png',
    logoAsset: 'titan.png',
  },
  {
    ticker: 'HINDUNILVR.NS',
    name: 'Hindustan Unilever',
    shortName: 'HUL',
    aliases: ['HINDUNILVR', 'HINDUNILVR.NS', 'HUL', 'HINDUSTAN UNILEVER'],
    market: 'IN',
    sector: 'Consumer Defensive',
    logo: '/company-logos/hindustan-unilever.svg',
    logoAsset: 'hindustan-unilever.svg',
  },
  {
    ticker: 'BHARTIARTL.NS',
    name: 'Bharti Airtel',
    shortName: 'Airtel',
    aliases: ['BHARTIARTL', 'BHARTIARTL.NS', 'AIRTEL', 'BHARTI AIRTEL'],
    market: 'IN',
    sector: 'Communication Services',
    logo: '/company-logos/bharti-airtel.svg',
    logoAsset: 'bharti-airtel.svg',
  },
  {
    ticker: 'ASIANPAINT.NS',
    name: 'Asian Paints',
    shortName: 'Asian Paints',
    aliases: ['ASIANPAINT', 'ASIANPAINT.NS', 'ASIAN PAINTS'],
    market: 'IN',
    sector: 'Basic Materials',
    logo: '/company-logos/asian-paints.svg',
    logoAsset: 'asian-paints.svg',
  },
];

export const ALL_STOCKS = [...INDIAN_STOCKS, ...US_STOCKS];

/**
 * Returns currency info (currency code and symbol) for a given ticker or currency string.
 */
export function getStockCurrency(ticker = '', explicitCurrency = null) {
  if (explicitCurrency === 'INR') {
    return { currency: 'INR', symbol: '₹' };
  }
  if (explicitCurrency === 'USD') {
    return { currency: 'USD', symbol: '$' };
  }
  const clean = (ticker || '').trim().toUpperCase();
  if (clean.endsWith('.NS') || clean.endsWith('.BO')) {
    return { currency: 'INR', symbol: '₹' };
  }
  return { currency: 'USD', symbol: '$' };
}

/**
 * Formats a monetary amount into readable formatted string with correct currency.
 */
export function formatMoney(val, ticker = '', explicitCurrency = null, decimals = 2) {
  if (val === null || val === undefined || isNaN(val)) return 'Unavailable';
  const { symbol, currency } = getStockCurrency(ticker, explicitCurrency);
  return `${symbol}${Number(val).toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`;
}

/**
 * Formats large monetary figures (Market Cap, Revenue, Debt, FCF) with proper scale and currency.
 */
export function formatLargeMoney(val, ticker = '', explicitCurrency = null) {
  if (val === null || val === undefined || isNaN(val)) return 'Unavailable';
  const { symbol, currency } = getStockCurrency(ticker, explicitCurrency);
  const num = Number(val);
  const abs = Math.abs(num);
  const sign = num < 0 ? '-' : '';

  if (abs >= 1e12) {
    return `${sign}${symbol}${(abs / 1e12).toFixed(2)}T ${currency}`;
  }
  if (abs >= 1e9) {
    return `${sign}${symbol}${(abs / 1e9).toFixed(2)}B ${currency}`;
  }
  if (abs >= 1e6) {
    return `${sign}${symbol}${(abs / 1e6).toFixed(2)}M ${currency}`;
  }
  if (abs >= 1e3) {
    return `${sign}${symbol}${(abs / 1e3).toFixed(2)}K ${currency}`;
  }
  return `${sign}${symbol}${abs.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${currency}`;
}
