const { randomBytes } = require("node:crypto");
const headers = { "X-Twiggy": "web" };
const home = {
  city: "Bengaluru",
  line: "Flat 4, Lake View",
  area: "Indiranagar",
  pincode: "560038",
  lat: 12.9784,
  lng: 77.6408,
};

/** Give a browser an account that is ready to order. Call it before the first page. */
async function member(request, url) {
  const send = async (method, path, data) => {
    const r = await request[method](`${url}/api/${path}`, { headers, data });
    if (!r.ok()) throw new Error(`${path} ${r.status()} ${await r.text()}`);
  };
  const credentials = {
    email: randomBytes(8).toString("hex") + "@example.org",
    password: randomBytes(16).toString("hex"),
  };
  await send("post", "signup", { credentials, profile: { budget: 800 } });
  await send("put", "address", home);
  await send("patch", "profile", { confirmed: true });
  return credentials;
}
module.exports = { member };
