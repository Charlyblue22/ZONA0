/* Zona Cero — Modo Sapo (Vista pública solo lectura, cero datos sensibles) */

(() => {
  const { apiFetch, drawBracketConnectors, escapeHtml, showToast } = window.ZonaCero;

  let currentTorneoId = null;

  function switchTab(tabName) {
    document.querySelectorAll(".module-section").forEach((s) => s.classList.remove("active"));
    const target = document.getElementById(`pub-sec-${tabName}`);
    if (target) target.classList.add("active");

    document.querySelectorAll(".pub-tab-btn").forEach((btn) => {
      const isMatch = btn.dataset.pubTab === tabName;
      btn.classList.toggle("active", isMatch);
      if (btn.classList.contains("btn")) {
        btn.classList.toggle("btn-primary", isMatch);
      }
    });

    if (tabName === "elo") {
      loadPublicElo();
    } else if (tabName === "torneos") {
      loadPublicTorneos();
    } else if (currentTorneoId) {
      if (tabName === "llaves") {
        requestAnimationFrame(() =>
          drawBracketConnectors(document.getElementById("pub-bracket-stage"))
        );
      }
      loadPublicTorneoDetalle(currentTorneoId);
    }
  }

  async function loadPublicTorneos() {
    try {
      const res = await apiFetch("/api/publico/torneos/");
      const select = document.getElementById("pub-torneo-select");
      const listWrap = document.getElementById("pub-torneos-list");
      const torneos = res.torneos || [];

      if (select) {
        const prev = select.value || currentTorneoId;
        select.innerHTML = torneos.length
          ? torneos
              .map(
                (t) =>
                  `<option value="${t.id}">${escapeHtml(t.nombre)} — ${escapeHtml(t.categoria)} (${escapeHtml(t.institucion)}) [${escapeHtml(t.estado)}]</option>`
              )
              .join("")
          : '<option value="">Sin torneos disponibles</option>';
        if (prev && torneos.some((t) => String(t.id) === String(prev))) {
          select.value = prev;
        }
        currentTorneoId = select.value ? Number(select.value) : null;
      }

      if (listWrap) {
        if (!torneos.length) {
          listWrap.innerHTML = '<p class="text-muted">Aún no hay torneos públicos disponibles.</p>';
        } else {
          listWrap.innerHTML = torneos
            .map(
              (t) => `
              <article class="stat-card" style="cursor:pointer;" data-open-torneo="${t.id}">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                  <strong>${escapeHtml(t.nombre)}</strong>
                  <span class="badge badge-${t.estado === "ACTIVO" ? "activo" : "archivado"}">${escapeHtml(t.estado)}</span>
                </div>
                <div class="text-muted" style="font-size:0.84rem;margin-top:6px;">
                  ${escapeHtml(t.institucion)} • ${escapeHtml(t.categoria)}<br>
                  Fecha: ${escapeHtml(t.fecha)} • Inscritos: ${t.total_inscritos}
                </div>
                ${
                  t.podio && t.podio.oro
                    ? `<div style="margin-top:8px;font-size:0.84rem;color:#fbbf24;">🥇 ${escapeHtml(t.podio.oro)}</div>`
                    : ""
                }
              </article>`
            )
            .join("");
          listWrap.querySelectorAll("[data-open-torneo]").forEach((card) => {
            card.addEventListener("click", () => {
              currentTorneoId = Number(card.dataset.openTorneo);
              if (select) select.value = String(currentTorneoId);
              switchTab("grupos");
            });
          });
        }
      }
      if (currentTorneoId) {
        loadPublicTorneoDetalle(currentTorneoId);
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function loadPublicTorneoDetalle(torneoId) {
    if (!torneoId) return;
    try {
      const data = await apiFetch(`/api/publico/torneos/${torneoId}/`);
      renderInscritos(data.inscritos || []);
      renderGrupos(data.grupos || []);
      renderLlaves(data.llaves || [], data.tercer_lugar);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function renderInscritos(inscritos) {
    const wrap = document.getElementById("pub-inscritos-wrap");
    if (!wrap) return;
    if (!inscritos.length) {
      wrap.innerHTML = '<p class="text-muted">Sin inscritos registrados.</p>';
      return;
    }
    wrap.innerHTML = `
      <div class="table-wrap">
        <table class="responsive-cards">
          <thead><tr><th>Nombre</th><th>ELO</th></tr></thead>
          <tbody>
            ${inscritos
              .map(
                (i) => `
              <tr>
                <td data-label="Nombre"><strong>${escapeHtml(i.nombre_jugador)}</strong></td>
                <td data-label="ELO"><strong class="text-primary">${i.seed_elo}</strong></td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>`;
  }

  function renderGrupos(grupos) {
    const wrap = document.getElementById("pub-grupos-wrap");
    if (!wrap) return;
    if (!grupos.length) {
      wrap.innerHTML = '<div class="card"><p class="text-muted">Aún no se han armado grupos para este torneo.</p></div>';
      return;
    }
    wrap.innerHTML = grupos
      .map(
        (g) => `
      <section class="card">
        <div class="card-header">
          <h3 class="card-title"><span class="light-dot light-${escapeHtml(g.estado_luz)}"></span> ${escapeHtml(g.titulo)}</h3>
          <span class="badge badge-archivado">${escapeHtml(g.estado_luz.replace("_", " "))}</span>
        </div>
        <div class="grid-2">
          <div>
            <h4 style="margin:0 0 8px;font-size:0.9rem;color:#93a4be;">Posiciones</h4>
            <table class="responsive-cards">
              <thead><tr><th>Pos</th><th>Jugador</th><th>PJ</th><th>Pts</th><th>Dif.S</th><th>Dif.T</th></tr></thead>
              <tbody>
                ${g.posiciones
                  .map(
                    (pos) => `
                  <tr>
                    <td data-label="Pos"><strong>${pos.puesto}°</strong></td>
                    <td data-label="Jugador">${escapeHtml(pos.nombre_jugador)}</td>
                    <td data-label="PJ">${pos.jugados}</td>
                    <td data-label="Pts"><strong>${pos.puntos_tabla}</strong></td>
                    <td data-label="Dif. Sets">${pos.diff_sets}</td>
                    <td data-label="Dif. Tantos">${pos.diff_tantos}</td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
          <div>
            <h4 style="margin:0 0 8px;font-size:0.9rem;color:#93a4be;">Partidos</h4>
            ${
              g.partidos.length
                ? g.partidos
                    .map(
                      (p) => `
                  <div class="match-card" style="margin-bottom:8px;">
                    <div class="match-player ${p.ganador_nombre === p.jugador1_nombre ? "is-winner" : ""}">
                      <span>${escapeHtml(p.jugador1_nombre)}</span>
                      <strong>${p.sets_j1}</strong>
                    </div>
                    <div class="match-player ${p.ganador_nombre === p.jugador2_nombre ? "is-winner" : ""}">
                      <span>${escapeHtml(p.jugador2_nombre)}</span>
                      <strong>${p.sets_j2}</strong>
                    </div>
                    <div class="text-muted" style="font-size:0.78rem;margin-top:4px;display:flex;justify-content:space-between;">
                      <span>${p.mesa ? `Mesa ${p.mesa}` : "Mesa s/a"} • ${escapeHtml(p.estado_display)}</span>
                      <span>${(p.sets || []).map((s) => `${s.p1}-${s.p2}`).join(" / ")}</span>
                    </div>
                  </div>`
                    )
                    .join("")
                : '<p class="text-muted">Partidos pendientes de generación.</p>'
            }
          </div>
        </div>
      </section>`
      )
      .join("");
  }

  function renderLlaves(rondas, tercer) {
    const wrap = document.getElementById("pub-llaves-wrap");
    if (!wrap) return;
    if (!rondas.length) {
      wrap.innerHTML = '<p class="text-muted">Las llaves eliminatorias aún no se han generado.</p>';
      return;
    }
    let html = '<div class="bracket-scroll"><div class="bracket-stage" id="pub-bracket-stage"><svg class="bracket-svg-layer" aria-hidden="true"></svg>';
    rondas.forEach((r) => {
      html += `<div class="bracket-col"><div class="bracket-col-title"><span>${escapeHtml(r.ronda_nombre)}</span><small>${r.partidos.length}</small></div><div class="bracket-col-matches">`;
      r.partidos.forEach((p) => {
        const nextAttr = p.siguiente_partido_id ? `data-next-id="${p.siguiente_partido_id}"` : "";
        html += `
          <div class="match-card ${p.estado === "TERMINADO" ? "winner-done" : ""}" data-bracket-id="${p.id}" ${nextAttr}>
            <div class="match-player ${p.ganador_id && p.ganador_id === p.jugador1_id ? "is-winner" : ""}">
              <span>${p.seed_j1 ? `[${p.seed_j1}] ` : ""}${escapeHtml(p.jugador1_nombre)}</span>
              <strong>${p.es_bye ? "BYE" : p.sets_j1}</strong>
            </div>
            <div class="match-player ${p.ganador_id && p.ganador_id === p.jugador2_id ? "is-winner" : ""}">
              <span>${p.seed_j2 ? `[${p.seed_j2}] ` : ""}${escapeHtml(p.jugador2_nombre)}</span>
              <strong>${p.es_bye ? "BYE" : p.sets_j2}</strong>
            </div>
            <div class="text-muted" style="font-size:0.75rem;margin-top:4px;">
              ${p.mesa ? `Mesa ${p.mesa} • ` : ""}${escapeHtml(p.estado_display)}
            </div>
          </div>`;
      });
      html += "</div></div>";
    });
    if (tercer) {
      html += `
        <div class="bracket-col">
          <div class="bracket-col-title"><span>3er Lugar</span></div>
          <div class="bracket-col-matches">
            <div class="match-card ${tercer.estado === "TERMINADO" ? "winner-done" : ""}">
              <div class="match-player ${tercer.ganador_id && tercer.ganador_id === tercer.jugador1_id ? "is-winner" : ""}">
                <span>${escapeHtml(tercer.jugador1_nombre)}</span><strong>${tercer.sets_j1}</strong>
              </div>
              <div class="match-player ${tercer.ganador_id && tercer.ganador_id === tercer.jugador2_id ? "is-winner" : ""}">
                <span>${escapeHtml(tercer.jugador2_nombre)}</span><strong>${tercer.sets_j2}</strong>
              </div>
            </div>
          </div>
        </div>`;
    }
    html += "</div></div>";
    wrap.innerHTML = html;

    const stage = document.getElementById("pub-bracket-stage");
    requestAnimationFrame(() => drawBracketConnectors(stage));
    window.onresize = () => drawBracketConnectors(document.getElementById("pub-bracket-stage"));
  }

  async function loadPublicElo() {
    const instSel = document.getElementById("pub-elo-inst");
    const catSel = document.getElementById("pub-elo-cat");
    const wrap = document.getElementById("pub-elo-wrap");
    if (!wrap) return;
    const params = new URLSearchParams();
    if (instSel && instSel.value) params.set("institucion", instSel.value);
    if (catSel && catSel.value) params.set("categoria", catSel.value);

    try {
      const res = await apiFetch(`/api/publico/elo/?${params.toString()}`);
      if (instSel && instSel.options.length <= 1) {
        instSel.innerHTML = '<option value="">Todas</option>' +
          (res.instituciones || []).map((x) => `<option value="${escapeHtml(x)}">${escapeHtml(x)}</option>`).join("");
      }
      if (catSel) {
        const curCat = catSel.value;
        catSel.innerHTML = '<option value="">Todas</option>' +
          (res.categorias || []).map((x) => `<option value="${escapeHtml(x)}">${escapeHtml(x)}</option>`).join("");
        catSel.value = curCat;
      }
      const list = res.ranking || [];
      if (!list.length) {
        wrap.innerHTML = '<p class="text-muted">No hay registros ELO aún.</p>';
        return;
      }
      wrap.innerHTML = `
        <div class="table-wrap">
          <table class="responsive-cards">
            <thead><tr><th>#</th><th>Jugador</th><th>Institución / Cat.</th><th>Club</th><th>ELO</th><th>PJ (V-D)</th></tr></thead>
            <tbody>
              ${list
                .map(
                  (r, i) => `
                <tr>
                  <td data-label="#"><strong>${i + 1}</strong></td>
                  <td data-label="Jugador"><strong>${escapeHtml(r.jugador_nombre)}</strong></td>
                  <td data-label="Cat.">${escapeHtml(r.institucion)} / ${escapeHtml(r.categoria)}</td>
                  <td data-label="Club">${escapeHtml(r.club || "-")}</td>
                  <td data-label="ELO"><strong class="text-primary">${r.elo_actual}</strong></td>
                  <td data-label="Record">${r.partidos_jugados} (${r.victorias}-${r.derrotas})</td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>`;
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const sel = document.getElementById("pub-torneo-select");
    if (sel && sel.value) {
      currentTorneoId = Number(sel.value);
    }
    if (sel) {
      sel.addEventListener("change", () => {
        currentTorneoId = sel.value ? Number(sel.value) : null;
        if (currentTorneoId) loadPublicTorneoDetalle(currentTorneoId);
      });
    }
    document.querySelectorAll(".pub-tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.pubTab));
    });
    const refBtn = document.getElementById("btn-pub-refresh");
    if (refBtn) refBtn.addEventListener("click", loadPublicTorneos);
    const instSel = document.getElementById("pub-elo-inst");
    const catSel = document.getElementById("pub-elo-cat");
    if (instSel) instSel.addEventListener("change", loadPublicElo);
    if (catSel) catSel.addEventListener("change", loadPublicElo);

    loadPublicTorneos();
  });
})();
