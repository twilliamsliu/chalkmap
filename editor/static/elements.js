/** Makes an element: `props` are attributes, with "class", "text" and "on…" (listeners) read as such;
 * true makes an attribute with no value, and false or null leaves it out.
 * @param {string} tag
 * @param {object} [props]
 * @param {(Node|string)[]} [children]
 * @returns {HTMLElement} */
export function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, "");
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  node.append(...children);
  return node;
}
