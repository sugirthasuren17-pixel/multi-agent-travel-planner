export function money(value, currency = "INR") {
  if (value == null || Number.isNaN(Number(value))) return "-";
  try {
    return new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 0 }).format(value);
  } catch {
    return `${Math.round(value).toLocaleString("en-IN")} ${currency}`;
  }
}

export const INTEREST_OPTIONS = ["nature", "food", "culture", "history", "shopping", "adventure", "beaches", "wellness"];

// Returns a map of field -> message. An empty object means the form is valid.
export function validateTripForm(form) {
  const errors = {};
  if (!form.origin || form.origin.trim().length < 2) errors.origin = "Enter where you are travelling from.";
  if (!form.start_date) errors.start_date = "Choose a start date.";
  if (!form.end_date) errors.end_date = "Choose an end date.";
  if (form.start_date && form.end_date) {
    const days = (new Date(form.end_date) - new Date(form.start_date)) / 86400000;
    if (days < 0) errors.end_date = "The end date must be on or after the start date.";
    else if (days > 30) errors.end_date = "Trips longer than 31 days are not supported yet.";
  }
  const budget = Number(form.budget);
  if (!budget || budget <= 0) errors.budget = "Enter a budget greater than zero.";
  const travellers = Number(form.travellers);
  if (!Number.isInteger(travellers) || travellers < 1 || travellers > 20) errors.travellers = "Between 1 and 20 travellers.";
  return errors;
}

// Converts the form into the exact shape the API expects.
export function toTripRequest(form) {
  return {
    origin: form.origin.trim(),
    destination: form.destination.trim() || null,
    start_date: form.start_date,
    end_date: form.end_date,
    budget: Number(form.budget),
    currency: form.currency,
    travellers: Number(form.travellers),
    interests: form.interests,
    accommodation_pref: form.accommodation_pref || "any",
    transport_pref: form.transport_pref || "any",
    special_requirements: form.special_requirements.trim(),
  };
}

export const STATUS_LABEL = {
  approved: "Approved by the Critic",
  needs_attention: "Needs your attention",
  failed: "Could not plan",
};
