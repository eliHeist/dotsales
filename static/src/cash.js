// Dedicated single-device register. The service worker only stores public assets.
const el = (id) => document.getElementById(id);
const money = (n) => n.toLocaleString("en-UG");
const statusLine = (text) => (el("status").textContent = text);
const bytes = new TextEncoder();
let db,
  key,
  salt,
  state,
  busy = false,
  cart = [];
function store(value) {
  return new Promise((resolve, reject) => {
    const tx = db.transaction(
      "register",
      value === undefined ? "readonly" : "readwrite",
    );
    const table = tx.objectStore("register");
    const op =
      value === undefined
        ? table.get("data")
        : value === null
          ? table.delete("data")
          : table.put(value, "data");
    tx.oncomplete = () => resolve(op.result);
    tx.onabort = () => reject(tx.error);
  });
}
async function persist(next) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ciphertext = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv },
    key,
    bytes.encode(JSON.stringify(next)),
  );
  await store({ salt, iv, ciphertext });
  state = next;
}
async function remote() {
  const response = await fetch("/cash/sync/", { cache: "no-store" });
  if (!response.ok)
    throw Error(
      "Sign in to the online workspace and select the correct branch.",
    );
  const { csrf, ...snapshot } = await response.json();
  if (state && state.owner !== snapshot.owner)
    throw Error("Switch back to the original cashier and branch.");
  return { csrf, snapshot };
}
async function unlock(event) {
  event.preventDefault();
  if (busy) return;
  busy = true;
  try {
    const saved = await store();
    salt = saved?.salt || crypto.getRandomValues(new Uint8Array(16));
    const material = await crypto.subtle.importKey(
      "raw",
      bytes.encode(el("secret").value),
      "PBKDF2",
      false,
      ["deriveKey"],
    );
    el("secret").value = "";
    key = await crypto.subtle.deriveKey(
      { name: "PBKDF2", salt, iterations: 600000, hash: "SHA-256" },
      material,
      { name: "AES-GCM", length: 256 },
      false,
      ["encrypt", "decrypt"],
    );
    if (saved) {
      const plain = await crypto.subtle.decrypt(
        { name: "AES-GCM", iv: saved.iv },
        key,
        saved.ciphertext,
      );
      state = JSON.parse(new TextDecoder().decode(plain));
    } else {
      const { snapshot } = await remote();
      await persist({ ...snapshot, pending: [] });
    }
    el("unlock").hidden = true;
    el("register").hidden = false;
    render();
  } catch (err) {
    statusLine(
      err.name === "OperationError"
        ? "Cannot unlock local data. Check your passphrase."
        : err.message,
    );
  } finally {
    busy = false;
  }
  if (state) await sync();
}
function available(product) {
  const reserved = [
    ...state.pending.flatMap((order) => order.items),
    ...cart,
  ].filter((i) => i.batch === product.batch);
  return (
    Math.round(
      (Number(product.qty) - reserved.reduce((a, i) => a + Number(i.qty), 0)) *
        100,
    ) / 100
  );
}
const itemTotal = (i) => Math.floor((Math.round(i.qty * 100) * i.price) / 100);
const total = (items) => items.reduce((v, i) => v + itemTotal(i), 0);
function printReceipt(order) {
  el("receipt").textContent = [
    state.branch,
    "Provisional cash receipt · " + order.id,
    order.time,
    ...order.items.map(
      (i) =>
        i.label + " × " + i.qty + "  " + money(itemTotal(i)) + " " + i.serials,
    ),
    "Total UGX " + money(total(order.items)),
    "Cash " +
      money(order.paid) +
      "  Change " +
      money(order.paid - total(order.items)),
  ].join("\n");
  el("print").hidden = false;
}
function row(parent, label, action, fn) {
  const p = document.createElement("div");
  p.className = "pair";
  p.append(document.createTextNode(label));
  const button = document.createElement("button");
  button.textContent = action;
  button.className = "secondary";
  button.onclick = fn;
  p.append(button);
  el(parent).append(p);
}
function render() {
  el("branch").textContent = state.branch;
  const selected = el("product").value;
  el("product").replaceChildren(new Option("Choose a product", ""));
  for (const p of state.products) {
    if (available(p) > 0)
      el("product").add(
        new Option(
          p.label +
            " · #" +
            p.batch +
            " · " +
            available(p) +
            " available · UGX " +
            money(p.price),
          p.batch,
        ),
      );
  }
  if (Array.from(el("product").options).some((option) => option.value === selected)) {
    el("product").value = selected;
  } else {
    el("serials").value = "";
  }
  el("record").disabled = !cart.length || state.blocked;
  el("basket").textContent = cart.length ? "" : "Add an item to start a sale.";
  cart.forEach((i, n) =>
    row(
      "basket",
      i.label + " × " + i.qty + " · " + money(itemTotal(i)),
      "Remove",
      () => {
        if (!busy) {
          cart.splice(n, 1);
          render();
        }
      },
    ),
  );
  el("total").textContent = "UGX " + money(total(cart));
  el("queue").textContent = state.pending.length ? "" : "No pending receipts.";
  for (const o of state.pending) {
    row(
      "queue",
      o.id.slice(0, 8) +
        " · UGX " +
        money(total(o.items)) +
        " · " +
        (o.error || "Pending"),
      "View",
      () => printReceipt(o),
    );
    if (o.error)
      row(
        "queue",
        "Only after manual reconciliation",
        "Mark resolved",
        async () => {
          if (
            !busy &&
            confirm(
              "Clear this local receipt after recording the adjustment online?",
            )
          ) {
            busy = true;
            try {
              await persist({
                ...state,
                pending: state.pending.filter((x) => x.id !== o.id),
              });
              render();
            } finally {
              busy = false;
            }
          }
        },
      );
  }
  statusLine(
    (navigator.onLine ? "Connected" : "Offline") +
      " · " +
      state.pending.length +
      " pending" +
      (state.blocked ? " · Open a shift online" : ""),
  );
}
async function sync() {
  if (busy || !state || !navigator.onLine || cart.length) return;
  busy = true;
  statusLine("Synchronizing…");
  try {
    const { csrf } = await remote();
    for (const order of [...state.pending]) {
      const response = await fetch("/cash/sync/", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
        body: JSON.stringify(order),
      });
      if (response.status === 409) {
        const result = await response.json();
        order.error = result.error;
        await persist(state);
        continue;
      }
      if (!response.ok) throw Error("Sign in again to synchronize.");
      const result = await response.json();
      if (!result.number) throw Error("No receipt confirmation.");
      // Keep the prior snapshot conservative if connectivity drops after posting.
      const products = state.products.map((p) => {
        const sold = order.items.filter((i) => i.batch === p.batch);
        const codes = sold.flatMap((i) => i.serials.split(" "));
        return {
          ...p,
          qty: Number(p.qty) - sold.reduce((n, i) => n + Number(i.qty), 0),
          codes: p.codes.filter((code) => !codes.includes(code)),
        };
      });
      await persist({
        ...state,
        products,
        pending: state.pending.filter((x) => x.id !== order.id),
      });
    }
    const { snapshot } = await remote();
    await persist({ ...snapshot, pending: state.pending });
    render();
    statusLine(
      state.pending.length
        ? "Review conflicts before clearing receipts."
        : state.blocked
          ? "Open a shift online."
          : "Synchronized · " + new Date().toLocaleTimeString(),
    );
  } catch (err) {
    render();
    statusLine(err.message + " · " + state.pending.length + " pending");
  } finally {
    busy = false;
  }
}
el("scan").onkeydown = (e) => {
  if (e.key !== "Enter") return;
  e.preventDefault();
  const code = e.target.value.trim();
  const p = state.products.find(
    (x) =>
      code &&
      available(x) > 0 &&
      (x.barcode === code || x.codes.includes(code)),
  );
  if (!p) {
    el("product").value = "";
    el("serials").value = "";
    e.target.select();
    return statusLine("No matching stock.");
  }
  el("product").value = p.batch;
  el("serials").value = p.codes.includes(code) ? code : "";
  e.target.value = "";
};
el("product").onchange = () => {
  el("serials").value = "";
};
el("item").onsubmit = (e) => {
  e.preventDefault();
  if (busy || state.blocked)
    return statusLine("Wait for sync or open a shift online.");
  const p = state.products.find((x) => x.batch === Number(el("product").value));
  const qty = el("qty").value;
  const codes = el("serials").value.trim().split(/\s+/).filter(Boolean);
  const used = [...cart, ...state.pending.flatMap((o) => o.items)].flatMap(
    (i) => i.serials.split(" "),
  );
  if (!p || Number(qty) > available(p) || cart.length >= 100)
    return statusLine("Check stock quantity or basket size.");
  if (
    p.expiry &&
    p.expiry <
      new Date().toLocaleDateString("sv-SE", { timeZone: "Africa/Kampala" })
  )
    return statusLine("Expired stock.");
  if (
    (p.tracked ? Number(qty) : 0) !== codes.length ||
    new Set(codes).size !== codes.length ||
    codes.some((c) => !p.codes.includes(c) || used.includes(c))
  )
    return statusLine("Check device IMEIs.");
  const line = {
    batch: p.batch,
    label: p.label,
    qty,
    price: p.price,
    serials: codes.join(" "),
  };
  if (!itemTotal(line)) return statusLine("Check line price.");
  cart.push(line);
  e.target.reset();
  render();
};
el("sale").onsubmit = async (e) => {
  e.preventDefault();
  if (busy || !cart.length || state.blocked) return;
  const paid = Number(el("paid").value);
  if (paid < total(cart)) return statusLine("Enter full payment.");
  busy = true;
  try {
    const receipt = {
      id: crypto.randomUUID(),
      owner: state.owner,
      shift: state.shift,
      items: cart,
      paid,
      time: new Date().toISOString(),
    };
    await persist({ ...state, pending: [...state.pending, receipt] });
    cart = [];
    e.target.reset();
    render();
    printReceipt(receipt);
  } catch (err) {
    statusLine("Sale not saved. Check device storage.");
    return;
  } finally {
    busy = false;
  }
  await sync();
};
el("lock").onclick = () => location.reload();
el("print").onclick = () => window.print();
el("clear").onclick = async () => {
  if (state.pending.length || busy || cart.length)
    return statusLine("Finish the basket and resolve pending receipts before clearing.");
  if (confirm("Remove the saved register from this device?")) {
    await store(null);
    location.reload();
  }
};
el("sync").onclick = () => {
  if (!navigator.onLine) return statusLine("Offline. Reconnect to sync pending receipts.");
  if (cart.length) return statusLine("Finish the current basket first.");
  return sync();
};
window.addEventListener("online", sync);
window.addEventListener("offline", () => {
  if (state) render();
});
async function start() {
  if (!navigator.serviceWorker || !navigator.locks)
    throw Error(
      "Use HTTPS and a browser supporting service workers and Web Locks.",
    );
  await navigator.serviceWorker.register("/cash/sw.js");
  await navigator.serviceWorker.ready;
  // Keep existing registers and pending receipts accessible across the rebrand.
  const registerKey = "dotsales-register";
  await navigator.locks.request(
    registerKey,
    { ifAvailable: true },
    async (lock) => {
      if (!lock) return statusLine("Close the other cash register tab first.");
      db = await new Promise((resolve, reject) => {
        const req = indexedDB.open(registerKey, 1);
        req.onupgradeneeded = () => req.result.createObjectStore("register");
        req.onerror = () => reject(req.error);
        req.onsuccess = () => resolve(req.result);
      });
      const saved = await store();
      statusLine(
        saved
          ? "Local register locked."
          : "Connect and sign in online before setting up this register.",
      );
      el("prompt").textContent = saved
        ? "Unlock register"
        : "Create a device passphrase";
      el("unlock").hidden = false;
      el("unlock").onsubmit = unlock;
      await new Promise((resolve) =>
        window.addEventListener("pagehide", resolve, { once: true }),
      );
    },
  );
}
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
start().catch((e) => statusLine(e.message));
