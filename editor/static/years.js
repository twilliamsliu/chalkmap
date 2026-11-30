// Years in the title and subtitle, rewritten when the map's sources are switched between 西元 and 民國
// (geomaps/years.py does the sources): a year of four digits, or a span, followed by 年; or 民國 and one to three
// digits before 年. Nothing else in the text is touched, so the user sees the change and can write it otherwise.

const FIRST_MINGUO_YEAR = 1912;     // 民國元年
const WESTERN_YEARS = /(?<!\d)(\d{4})(?:–(\d{4}))?(?!\d)(?=\s?年)/g;
const MINGUO_YEARS = /民國\s?(\d{1,3})(?:–(\d{1,3}))?(?!\d)(?=\s?年)/g;

const toMinguo = (year) => year - FIRST_MINGUO_YEAR + 1;
const toWestern = (year) => year + FIRST_MINGUO_YEAR - 1;

/** `text` with its years written as `choice` ("western" or "minguo") writes them.
 * @param {string} text @param {string} choice @returns {string} */
export function yearsWritten(text, choice) {
  if (!text) return text;
  if (choice === "minguo") {
    return text.replace(WESTERN_YEARS, (whole, first, last) => (Number(first) < FIRST_MINGUO_YEAR ? whole
      : `民國 ${toMinguo(Number(first))}${last ? `–${toMinguo(Number(last))}` : ""}`));
  }
  return text.replace(MINGUO_YEARS, (_, first, last) => `${toWestern(Number(first))}${last ? `–${toWestern(Number(last))}` : ""}`);
}

/** The recipe changes that switch the map's years: the sources' choice, and the title and subtitle rewritten.
 * @param {{title: string, subtitle: string}} recipe @param {string} choice @returns {object} */
export function switchedYears(recipe, choice) {
  return { years: choice, title: yearsWritten(recipe.title, choice), subtitle: yearsWritten(recipe.subtitle, choice) };
}
