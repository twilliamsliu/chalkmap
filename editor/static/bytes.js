// A file's bytes as base64, for what goes to the server or the shell inside JSON.

/** @param {Blob} blob @returns {Promise<string>} the bytes as base64, without the data: prefix */
export const base64Of = (blob) => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(String(reader.result).split(",")[1]);
  reader.onerror = () => reject(new Error("讀不到這個檔案"));
  reader.readAsDataURL(blob);
});
