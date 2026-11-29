// Facts about who runs the site. The pre-launch check (npm run prelaunch) fails while any value is REPLACE_ME
// or while legalReviewed is false, so the site cannot be launched by accident with placeholders.
export const SITE = {
  name: "RoadSight AI",
  operator: "REPLACE_ME",       // the person or organisation that runs the service, as it should appear in the legal pages
  contactEmail: "REPLACE_ME",   // a mailbox that is read, for privacy requests and questions
  domain: "REPLACE_ME",         // for example roadsight.example (without https://)
  jurisdiction: "India",        // whose law the terms refer to
  legalUpdated: "25 November 2026",
  legalReviewed: false,         // set to true only after a qualified person has read privacy and terms
};
