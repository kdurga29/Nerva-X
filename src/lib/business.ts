/** Owner-supplied business details. Empty values are intentionally not invented. */
export const BUSINESS_INFO = {
  name: 'Nerva X',
  legalName: '',
  supportEmail: '',
  privacyEmail: '',
  mailingAddress: '',
  registrationDetails: '',
} as const;

export const missingBusinessDetails = [
  'legal business name',
  'support/contact email',
  'privacy contact email',
  'mailing address',
  'registration and tax details',
] as const;
