// SKB section: live "SKB burned", copy CA, open SKR Launch on the coin page.
// Burned = 1,000,000,000 initial supply minus the supply Jupiter reports now (free public API,
// read by the visitor's browser: no server, no keys, no paid RPC).
(function () {
  "use strict";
  var MINT = "Gy1WJ2XZ5Nfz2f8tuBwckyva5kfxqpALtw5Pzr5uKBfL";
  var INITIAL = 1e9;
  var $ = function (id) { return document.getElementById(id); };

  function loadBurned() {
    var el = $("skb-burned"); if (!el) return;
    fetch("https://lite-api.jup.ag/tokens/v2/search?query=" + MINT)
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (list) {
        var t = (list || []).filter(function (x) { return x && x.id === MINT; })[0];
        var supply = t && +t.totalSupply;
        if (!(supply > 0) || supply > INITIAL) return;
        el.textContent = Math.round(INITIAL - supply).toLocaleString("en-US") + " SKB";
      })
      .catch(function (e) { console.warn("[skb]", e && e.message); });
  }

  function word(key, fallback) {
    try { var d = window.SKR_I18N && window.SKR_I18N.t && window.SKR_I18N.t[document.documentElement.lang]; return (d && d[key]) || fallback; } catch (e) { return fallback; }
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (!$("skb")) return;
    loadBurned();
    setInterval(loadBurned, 5 * 60000);

    var link = $("skb-launch");
    if (link && /Android/i.test(navigator.userAgent)) {
      var fallback = new URL("seekerlaunch/", location.href).href;
      link.href = "intent://token/" + MINT + "#Intent;scheme=seekerlaunch;package=com.duckerforge.seekerlaunch;S.browser_fallback_url=" + encodeURIComponent(fallback) + ";end";
      link.removeAttribute("target");
    }

    var btn = $("skb-copy");
    if (btn) btn.addEventListener("click", function () {
      var label = btn.textContent;
      var done = function () { btn.textContent = word("skbCopied", "Copied"); setTimeout(function () { btn.textContent = label; }, 1600); };
      var select = function () { var r = document.createRange(); r.selectNodeContents($("skb-ca")); var s = getSelection(); s.removeAllRanges(); s.addRange(r); };
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(MINT).then(done, select);
        else select();
      } catch (e) { select(); }
    });
  });
})();
