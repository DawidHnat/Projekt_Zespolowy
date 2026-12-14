export type PhoneDraft = { prefix: string; number: string };

export const groupPhoneDigits = (value: string) => value.replace(/\s/g, "").match(/.{1,3}/g)?.join(" ") ?? "";

/** Preserve explicit prefixes in stored numbers; legacy local numbers use Poland. */
export function splitPhone(value: string | null): PhoneDraft {
  if (!value) return { prefix: "+48", number: "" };
  const spaced = value.match(/^(\+[1-9]\d{0,2})\s+(.+)$/);
  if (spaced) return { prefix: spaced[1], number: groupPhoneDigits(spaced[2]) };
  // Legacy compact international numbers use a calling code, not an area code.
  const compact = value.replace(/[(). \-]/g, "");
  const prefix = compact.match(/^\+(1|7|20|27|30|31|32|33|34|36|39|40|41|43|44|45|46|47|48|49|51|52|53|54|55|56|57|58|60|61|62|63|64|65|66|81|82|84|86|90|91|92|93|94|95|98|\d{3})/);
  return prefix
    ? { prefix: `+${prefix[1]}`, number: groupPhoneDigits(compact.slice(prefix[0].length)) }
    : { prefix: "+48", number: groupPhoneDigits(value) };
}

export function phoneError({ prefix, number }: PhoneDraft): string | null {
  if (!/^\+[1-9]\d{0,2}$/.test(prefix)) return "Podaj prefiks kraju, np. +48 lub +44.";
  if (!/^[0-9 ]+$/.test(number)) return "Podaj numer telefonu, używając cyfr.";
  const digits = number.replace(/ /g, "");
  if (prefix === "+48" && digits.length !== 9) return "Polski numer powinien mieć 9 cyfr.";
  if (digits.length < 4 || prefix.length - 1 + digits.length < 7 || prefix.length - 1 + digits.length > 15)
    return "Podaj pełny numer telefonu (od 7 do 15 cyfr z prefiksem).";
  return null;
}

export function joinPhone(value: PhoneDraft): string {
  return `${value.prefix} ${groupPhoneDigits(value.number)}`;
}

export function formatPhone(value: string | null): string {
  return value ? joinPhone(splitPhone(value)) : "Nie podano";
}
