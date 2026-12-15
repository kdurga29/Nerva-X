/** Owner-supplied business details. Empty values are intentionally not invented. */
export const BUSINESS_INFO = {
  name: 'Nerva X',
  legalName: 'Durga Devi K',
  operator: 'Individual',
  country: 'India',
  supportEmail: 'durgadevi.2006@proton.me',
  privacyEmail: 'durgadevi.2006@proton.me',
  website: 'https://nerva-x.onrender.com',
  mailingAddress: '',
  registrationDetails: 'No registered company or GST number currently exists.',
} as const;

export const missingBusinessDetails = [
  'business address',
] as const;
