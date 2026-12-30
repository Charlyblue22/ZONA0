/* Zona Cero — Panel Operativo Completo (JS Vanilla + fetch API) */

(() => {
  const { apiFetch, drawBracketConnectors, escapeHtml, formatCLP, showToast } = window.ZonaCero;

  const root = document.getElementById("panel-root");
  if (!root) return;

  const state = {
    esAdmin: root.dataset.esAdmin === "true",
    esAdminPrincipal: root.dataset.esAdminPrincipal === "true",
    esArbitro: root.dataset.esArbitro === "true",
    miInstitucion: root.dataset.miInstitucion || "",
    torneoId: root.dataset.torneoInicial ? Number(root.dataset.torneoInicial) : null,
    torneos: [],
    moduloActivo: root.dataset.esArbitro === "true" ? "grupos" : "torneos",
    gruposCache: null,
    grupoSeleccionado: null,
  };

  function getTorneoActual() {
    return state.torneos.find((t) => t.id === state.torneoId) || null;
  }

  function syncPrintGrupoButtons() {
    const btnTodos = document.getElementById("btn-imprimir-a4");
    const btnSel = document.getElementById("btn-imprimir-grupo-sel");
    const heroA4 = document.getElementById("hero-btn-a4");

    if (!state.torneoId) {
      if (btnTodos) {
        btnTodos.href = "#";
        btnTodos.classList.add("is-disabled");
        btnTodos.setAttribute("aria-disabled", "true");
      }
      if (btnSel) {
        btnSel.href = "#";
        btnSel.textContent = "Imprimir grupo seleccionado";
        btnSel.classList.add("is-disabled");
        btnSel.setAttribute("aria-disabled", "true");
      }
      return;
    }

    const urlTodos = `/torneos/${state.torneoId}/grupos/imprimir/`;
    if (btnTodos) {
      btnTodos.href = urlTodos;
      btnTodos.classList.remove("is-disabled");
      btnTodos.removeAttribute("aria-disabled");
    }
    if (heroA4) heroA4.href = urlTodos;

    if (btnSel) {
      const grupos = (state.gruposCache && state.gruposCache.grupos) || [];
      const grupoActivo = grupos.find((g) => g.grupo_numero === state.grupoSeleccionado) || null;
      if (grupoActivo) {
        btnSel.href = `${urlTodos}?grupo=${grupoActivo.grupo_numero}`;
        btnSel.textContent = `Imprimir ${grupoActivo.titulo}`;
        btnSel.classList.remove("is-disabled");
        btnSel.removeAttribute("aria-disabled");
      } else {
        btnSel.href = "#";
        btnSel.textContent = "Imprimir grupo seleccionado";
        btnSel.classList.add("is-disabled");
        btnSel.setAttribute("aria-disabled", "true");
      }
    }
  }

  function syncTorneoSelectors() {
    const desk = document.getElementById("global-torneo-select");
    const mob = document.getElementById("mobile-torneo-select");
    const mobTop = document.getElementById("mobile-top-torneo-select");
    const html = state.torneos.length
      ? state.torneos
          .map(
            (t) =>
              `<option value="${t.id}">${escapeHtml(t.nombre)} (${escapeHtml(t.categoria)}) [${escapeHtml(t.estado)}]</option>`
          )
          .join("")
      : '<option value="">Sin torneos</option>';

    [desk, mob, mobTop].forEach((sel) => {
      if (!sel) return;
      sel.innerHTML = html;
      if (state.torneoId && state.torneos.some((t) => t.id === state.torneoId)) {
        sel.value = String(state.torneoId);
      } else if (state.torneos.length) {
        state.torneoId = state.torneos[0].id;
        sel.value = String(state.torneoId);
      } else {
        state.torneoId = null;
      }
    });

    syncPrintGrupoButtons();

    const tActual = getTorneoActual();
    const heroNom = document.getElementById("hero-torneo-nombre");
    const heroMeta = document.getElementById("hero-torneo-meta");
    const heroEst = document.getElementById("hero-torneo-estado");
    if (heroNom && heroMeta && heroEst) {
      if (tActual) {
        heroNom.textContent = tActual.nombre;
        heroEst.textContent = tActual.estado;
        heroMeta.textContent = `${tActual.institucion} • ${tActual.categoria} • Mejor de ${tActual.mejor_de_sets} sets • ${tActual.cantidad_mesas} mesas • ${tActual.total_inscritos} inscritos`;
      } else {
        heroNom.textContent = "Centro de Control Zona Cero";
        heroEst.textContent = "Panel Operativo";
        heroMeta.textContent = "Crea o selecciona un torneo para comenzar a gestionar inscripciones, grupos, llaves y ELO.";
      }
    }
    syncPermisosTorneoUI();
  }

  function switchModule(modName) {
    state.moduloActivo = modName;
    document.querySelectorAll(".module-section").forEach((s) => s.classList.remove("active"));
    const target = document.getElementById(`sec-${modName}`);
    if (target) target.classList.add("active");

    document.querySelectorAll(".nav-btn, .mob-nav-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.module === modName);
    });
    const drawer = document.getElementById("mobile-drawer");
    const backdrop = document.getElementById("mobile-drawer-backdrop");
    if (drawer) drawer.classList.remove("open");
    if (backdrop) backdrop.classList.remove("open");
    window.scrollTo({ top: 0, behavior: "smooth" });

    cargarModuloActual();
  }

  function cargarModuloActual() {
    switch (state.moduloActivo) {
      case "torneos":
        loadTorneos();
        break;
      case "inscripciones":
        loadInscripciones();
        break;
      case "grupos":
        loadGrupos();
        break;
      case "clasificacion":
        loadClasificacion();
        break;
      case "llaves":
        loadLlaves();
        break;
      case "mesas":
        loadMesas();
        break;
      case "caja":
        loadCaja();
        break;
      case "historial":
        loadHistorial();
        break;
      case "elo":
        loadEloRanking();
        break;
      case "admin":
        loadStaff();
        loadChat();
        loadOnline();
        break;
    }
  }

  /* =========================================================================
     Avance automático inteligente y bloqueo al definir ganador (Grupos y Llaves)
     ========================================================================= */
  function calcularSetsLive(setsArr, mejorDeSets) {
    const paraGanar = Math.floor(mejorDeSets / 2) + 1;
    let s1 = 0;
    let s2 = 0;
    let ganador = 0;
    let decisiveSetIdx = -1;
    for (let i = 0; i < setsArr.length; i++) {
      const s = setsArr[i];
      if (s.p1 === "" || s.p2 === "") continue;
      const p1 = parseInt(s.p1, 10);
      const p2 = parseInt(s.p2, 10);
      if (Number.isNaN(p1) || Number.isNaN(p2)) continue;
      const mayor = Math.max(p1, p2);
      const diff = Math.abs(p1 - p2);
      if (mayor < 11 || diff < 2 || (mayor > 11 && diff !== 2)) continue;
      if (p1 > p2) s1 += 1;
      else if (p2 > p1) s2 += 1;
      if (s1 === paraGanar) {
        ganador = 1;
        decisiveSetIdx = i;
        break;
      }
      if (s2 === paraGanar) {
        ganador = 2;
        decisiveSetIdx = i;
        break;
      }
    }
    return { s1, s2, ganador, decisiveSetIdx };
  }

  function shouldAutoAdvanceSet(cleanVal, partnerRawVal) {
    if (cleanVal.length >= 2) return true;
    if (cleanVal.length === 1) {
      // Dígitos 3..9 nunca inician un puntaje de 2 dígitos en un set a 11
      if (cleanVal >= "3" && cleanVal <= "9") return true;
      // Contra 11, los puntajes 0 y 2 son definitivos (11-0, 11-2)
      if ((cleanVal === "0" || cleanVal === "2") && partnerRawVal === "11") return true;
    }
    return false;
  }

  function focusNextEnabledInput(inputs, fromIdx) {
    for (let i = fromIdx + 1; i < inputs.length; i++) {
      if (!inputs[i].disabled) {
        inputs[i].focus();
        inputs[i].select();
        return;
      }
    }
  }

  function focusPrevEnabledInput(inputs, fromIdx) {
    for (let i = fromIdx - 1; i >= 0; i--) {
      if (!inputs[i].disabled) {
        inputs[i].focus();
        inputs[i].select();
        return;
      }
    }
  }

  function attachAutoAdvanceSetInputs(container, mejorDeSets = 5) {
    const inputs = Array.from(container.querySelectorAll(".set-input"));

    function syncCardLocks() {
      const sets = [];
      for (let i = 0; i < mejorDeSets; i++) {
        const el1 = container.querySelector(`.set-input[data-set-idx="${i}"][data-slot="p1"]`);
        const el2 = container.querySelector(`.set-input[data-set-idx="${i}"][data-slot="p2"]`);
        sets.push({ p1: el1 ? el1.value.trim() : "", p2: el2 ? el2.value.trim() : "" });
      }
      const { decisiveSetIdx } = calcularSetsLive(sets, mejorDeSets);
      for (let i = 0; i < mejorDeSets; i++) {
        const el1 = container.querySelector(`.set-input[data-set-idx="${i}"][data-slot="p1"]`);
        const el2 = container.querySelector(`.set-input[data-set-idx="${i}"][data-slot="p2"]`);
        const locked = decisiveSetIdx !== -1 && i > decisiveSetIdx;
        [el1, el2].forEach((el) => {
          if (!el) return;
          if (locked) el.value = "";
          el.disabled = locked;
          el.classList.toggle("set-locked", locked);
          if (el.parentElement && el.parentElement.classList.contains("set-box")) {
            el.parentElement.classList.toggle("set-locked", locked);
          }
        });
      }
    }

    // Aplicar bloqueo inicial si el partido ya tiene ganador
    syncCardLocks();

    inputs.forEach((inp, idx) => {
      inp.addEventListener("input", () => {
        const clean = inp.value.replace(/[^0-9]/g, "").slice(0, 2);
        inp.value = clean;
        syncCardLocks();
        const partnerSlot = inp.dataset.slot === "p1" ? "p2" : "p1";
        const partnerEl = container.querySelector(
          `.set-input[data-set-idx="${inp.dataset.setIdx}"][data-slot="${partnerSlot}"]`
        );
        const partnerVal = partnerEl ? partnerEl.value.trim() : "";
        if (shouldAutoAdvanceSet(clean, partnerVal)) {
          focusNextEnabledInput(inputs, idx);
        }
      });
      inp.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          focusNextEnabledInput(inputs, idx);
        } else if (ev.key === "Backspace" && inp.value === "") {
          focusPrevEnabledInput(inputs, idx);
        }
      });
    });
  }

  function buildSetInputsHtml(mejorDeSets, setsActuales) {
    let html = '<div class="sets-grid">';
    for (let i = 0; i < mejorDeSets; i++) {
      const s = (setsActuales && setsActuales[i]) || { p1: "", p2: "" };
      html += `
        <div class="set-box" title="Set ${i + 1}">
          <input type="text" inputmode="numeric" maxlength="2" class="set-input" data-set-idx="${i}" data-slot="p1" value="${escapeHtml(s.p1)}" placeholder="S${i + 1}">
          <span>-</span>
          <input type="text" inputmode="numeric" maxlength="2" class="set-input" data-set-idx="${i}" data-slot="p2" value="${escapeHtml(s.p2)}" placeholder="S${i + 1}">
        </div>`;
    }
    html += "</div>";
    return html;
  }

  function extractSetsFromCard(cardEl, mejorDeSets) {
    const sets = [];
    for (let i = 0; i < mejorDeSets; i++) {
      const p1El = cardEl.querySelector(`.set-input[data-set-idx="${i}"][data-slot="p1"]`);
      const p2El = cardEl.querySelector(`.set-input[data-set-idx="${i}"][data-slot="p2"]`);
      const p1 = p1El ? p1El.value.trim() : "";
      const p2 = p2El ? p2El.value.trim() : "";
      if (p1 !== "" || p2 !== "") {
        sets.push({ p1, p2 });
      }
    }
    return sets;
  }

  /* =========================================================================
     MÓDULO 1: TORNEOS Y PERMISOS
     ========================================================================= */
  async function loadTorneos() {
    try {
      const res = await apiFetch("/api/torneos/");
      state.torneos = res.torneos || [];
      syncTorneoSelectors();
      renderTorneosTable();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function renderTorneosTable() {
    const wrap = document.getElementById("torneos-list-wrap");
    if (!wrap) return;
    if (!state.torneos.length) {
      wrap.innerHTML = '<p class="text-muted">No hay torneos creados todavía.</p>';
      return;
    }
    wrap.innerHTML = `
      <div class="table-wrap">
        <table class="responsive-cards">
          <thead>
            <tr>
              <th>Torneo</th>
              <th>Institución / Cat.</th>
              <th>Fecha</th>
              <th>Config</th>
              <th>Estado</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            ${state.torneos
              .map(
                (t) => `
              <tr>
                <td data-label="Torneo">
                  <strong>${escapeHtml(t.nombre)}</strong>
                  <div class="text-muted" style="font-size:0.78rem;">${t.total_inscritos} inscritos • Juez: ${escapeHtml(t.juez || "-")}</div>
                </td>
                <td data-label="Inst./Cat.">${escapeHtml(t.institucion)}<br><small class="text-muted">${escapeHtml(t.categoria)}</small></td>
                <td data-label="Fecha">${escapeHtml(t.fecha)}</td>
                <td data-label="Config">Bo${t.mejor_de_sets} • ${t.cantidad_mesas}M • ${t.cantidad_grupos}G</td>
                <td data-label="Estado"><span class="badge badge-${t.estado.toLowerCase()}">${escapeHtml(t.estado)}</span></td>
                <td data-label="Acciones">
                  <div class="btn-group">
                    <button type="button" class="btn btn-sm btn-primary" data-act-sel="${t.id}">Seleccionar</button>
                    <button type="button" class="btn btn-sm" data-act-edit="${t.id}">Editar</button>
                    ${
                      t.estado !== "ACTIVO"
                        ? `<button type="button" class="btn btn-sm btn-success" data-act-estado="${t.id}" data-nuevo="ACTIVO">Activar</button>`
                        : `<button type="button" class="btn btn-sm btn-warning" data-act-estado="${t.id}" data-nuevo="ARCHIVADO">Archivar</button>`
                    }
                    <button type="button" class="btn btn-sm btn-danger" data-act-del="${t.id}">Eliminar</button>
                  </div>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>`;

    wrap.querySelectorAll("[data-act-sel]").forEach((b) =>
      b.addEventListener("click", () => {
        state.torneoId = Number(b.dataset.actSel);
        syncTorneoSelectors();
        showToast("Torneo activo seleccionado.", "success");
      })
    );
    wrap.querySelectorAll("[data-act-edit]").forEach((b) =>
      b.addEventListener("click", () => {
        const t = state.torneos.find((x) => x.id === Number(b.dataset.actEdit));
        if (!t) return;
        document.getElementById("t-id").value = t.id;
        document.getElementById("t-institucion").value = t.institucion;
        document.getElementById("t-nombre").value = t.nombre;
        document.getElementById("t-categoria").value = t.categoria;
        document.getElementById("t-juez").value = t.juez || "";
        document.getElementById("t-fecha").value = t.fecha;
        document.getElementById("t-sets").value = String(t.mejor_de_sets);
        document.getElementById("t-mesas").value = String(t.cantidad_mesas);
        document.getElementById("t-grupos").value = String(t.cantidad_grupos);
        document.getElementById("t-modo").value = t.modo;
        document.getElementById("t-cuota").value = String(t.cuota_inscripcion ?? 5000);
        document.getElementById("torneo-form-title").textContent = `Editando: ${t.nombre}`;
      })
    );
    wrap.querySelectorAll("[data-act-estado]").forEach((b) =>
      b.addEventListener("click", async () => {
        try {
          await apiFetch(`/api/torneos/${b.dataset.actEstado}/estado/`, {
            method: "POST",
            body: JSON.stringify({ estado: b.dataset.nuevo }),
          });
          showToast(`Estado actualizado a ${b.dataset.nuevo}.`, "success");
          loadTorneos();
        } catch (err) {
          showToast(err.message, "error");
        }
      })
    );
    wrap.querySelectorAll("[data-act-del]").forEach((b) =>
      b.addEventListener("click", async () => {
        if (!confirm("¿Eliminar este torneo? Su impacto en Ranking ELO se revertirá automáticamente.")) return;
        try {
          const res = await apiFetch(`/api/torneos/${b.dataset.actDel}/`, { method: "DELETE" });
          showToast(res.mensaje || "Torneo eliminado.", "success");
          loadTorneos();
        } catch (err) {
          showToast(err.message, "error");
        }
      })
    );
  }

  function syncPermisosTorneoUI() {
    const t = getTorneoActual();
    const admSel = document.getElementById("perm-admins-select");
    const arbSel = document.getElementById("perm-arbitros-select");
    if (!t || !admSel || !arbSel) return;
    const shared = new Set(t.admins_compartidos || []);
    const arbs = new Set(t.arbitros_asignados || []);
    Array.from(admSel.options).forEach((o) => { o.selected = shared.has(Number(o.value)); });
    Array.from(arbSel.options).forEach((o) => { o.selected = arbs.has(Number(o.value)); });
  }

  /* =========================================================================
     MÓDULO 2: INSCRIPCIONES (Flujo rápido con teclado + max 3 por grupo)
     ========================================================================= */
  async function loadInscripciones() {
    const wrap = document.getElementById("inscripciones-wrap");
    if (!wrap) return;
    if (!state.torneoId) {
      wrap.innerHTML = '<p class="text-muted">Selecciona o crea un torneo primero.</p>';
      return;
    }
    try {
      const res = await apiFetch(`/api/torneos/${state.torneoId}/inscripciones/`);
      const list = res.inscripciones || [];
      const badge = document.getElementById("ins-contador");
      if (badge) badge.textContent = `${list.length} inscritos`;
      if (!list.length) {
        wrap.innerHTML = '<p class="text-muted">Aún no hay jugadores inscritos.</p>';
        return;
      }
      const t = getTorneoActual();
      const maxG = t ? t.cantidad_grupos : 30;
      wrap.innerHTML = `
        <div class="table-wrap">
          <table class="responsive-cards">
            <thead><tr><th>#</th><th>Jugador</th><th>Club</th><th>ELO</th><th>Pago</th><th>Grupo (máx 3)</th><th>Acción</th></tr></thead>
            <tbody>
              ${list
                .map(
                  (i, idx) => `
                <tr>
                  <td data-label="#">${idx + 1}</td>
                  <td data-label="Jugador"><strong>${escapeHtml(i.nombre_jugador)}</strong></td>
                  <td data-label="Club">${escapeHtml(i.club || "-")}</td>
                  <td data-label="ELO">${i.seed_elo}</td>
                  <td data-label="Pago">
                    <select class="ins-pago-edit" data-ins-id="${i.id}" style="width:auto;min-width:130px;">
                      ${["EFECTIVO", "TRANSFERENCIA", "PENDIENTE", "BECADO", "POR_ASIGNAR"]
                        .map((ep) => `<option value="${ep}" ${i.estado_pago === ep ? "selected" : ""}>${ep}</option>`)
                        .join("")}
                    </select>
                  </td>
                  <td data-label="Grupo">
                    <input type="number" min="1" max="${maxG}" class="ins-grupo-edit" data-ins-id="${i.id}" value="${i.grupo_numero || ""}" placeholder="Sin grupo" style="width:92px;">
                  </td>
                  <td data-label="Acción">
                    <button type="button" class="btn btn-sm btn-danger" data-ins-del="${i.id}">Quitar</button>
                  </td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>`;

      wrap.querySelectorAll(".ins-pago-edit").forEach((sel) =>
        sel.addEventListener("change", async () => {
          try {
            await apiFetch(`/api/torneos/${state.torneoId}/inscripciones/${sel.dataset.insId}/`, {
              method: "PATCH",
              body: JSON.stringify({ estado_pago: sel.value }),
            });
            showToast("Estado de pago actualizado.", "success");
          } catch (err) {
            showToast(err.message, "error");
            loadInscripciones();
          }
        })
      );
      wrap.querySelectorAll(".ins-grupo-edit").forEach((inp) =>
        inp.addEventListener("change", async () => {
          try {
            await apiFetch(`/api/torneos/${state.torneoId}/inscripciones/${inp.dataset.insId}/`, {
              method: "PATCH",
              body: JSON.stringify({ grupo_numero: inp.value ? Number(inp.value) : null }),
            });
            showToast("Grupo asignado.", "success");
          } catch (err) {
            showToast(err.message, "error");
            loadInscripciones();
          }
        })
      );
      wrap.querySelectorAll("[data-ins-del]").forEach((btn) =>
        btn.addEventListener("click", async () => {
          if (!confirm("¿Eliminar inscripción?")) return;
          try {
            await apiFetch(`/api/torneos/${state.torneoId}/inscripciones/${btn.dataset.insDel}/`, {
              method: "DELETE",
            });
            loadInscripciones();
          } catch (err) {
            showToast(err.message, "error");
          }
        })
      );
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  /* =========================================================================
     MÓDULO 3: GRUPOS / TODOS CONTRA TODOS (Master-Detail + Planilla Unificada)
     ========================================================================= */
  async function loadGrupos() {
    const wrap = document.getElementById("grupos-wrap");
    if (!wrap) return;
    if (!state.torneoId) {
      wrap.innerHTML = '<div class="card"><p class="text-muted">Selecciona un torneo primero.</p></div>';
      return;
    }
    try {
      const data = await apiFetch(`/api/torneos/${state.torneoId}/grupos/`);
      state.gruposCache = data;
      const grupos = data.grupos || [];
      if (grupos.length && (state.grupoSeleccionado === null || !grupos.some((g) => g.grupo_numero === state.grupoSeleccionado))) {
        state.grupoSeleccionado = grupos[0].grupo_numero;
      } else if (!grupos.length) {
        state.grupoSeleccionado = null;
      }
      renderGruposData(data);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function etiquetaEstadoGrupo(estadoLuz) {
    if (estadoLuz === "TERMINADO") return "GRUPO TERMINADO";
    if (estadoLuz === "EN_PROCESO") return "EN PROCESO";
    return "POR COMENZAR";
  }

  function renderGruposData(data) {
    const wrap = document.getElementById("grupos-wrap");
    if (!wrap) return;
    const grupos = data.grupos || [];
    const arbs = data.arbitros || [];
    const bo = data.mejor_de_sets || 5;
    const maxMesas = data.cantidad_mesas || 30;
    const tActual = getTorneoActual();
    const catLabel = `${data.torneo_categoria || (tActual ? tActual.categoria : "")} — ${data.torneo_nombre || (tActual ? tActual.nombre : "")}`;

    if (!grupos.length) {
      syncPrintGrupoButtons();
      wrap.innerHTML = `
        <div class="card">
          <p class="text-muted" style="margin:0;">
            Aún no hay jugadores asignados a grupos. Ve a <strong>Inscripciones</strong> y asigna jugadores a un grupo (máx. 3 por grupo):
            los partidos se generarán automáticamente aquí.
          </p>
        </div>`;
      return;
    }

    const grupoActivo = grupos.find((g) => g.grupo_numero === state.grupoSeleccionado) || null;
    syncPrintGrupoButtons();

    // Columna izquierda: tarjetas de grupos
    const leftCardsHtml = grupos
      .map((g) => {
        const isSel = grupoActivo && g.grupo_numero === grupoActivo.grupo_numero;
        const estText = etiquetaEstadoGrupo(g.estado_luz);
        return `
          <button type="button" class="grupo-list-card ${isSel ? "selected" : ""}" data-select-grupo="${g.grupo_numero}">
            <div class="grupo-list-card-head">
              <span class="grupo-list-card-name">${escapeHtml(g.titulo)} (${g.jugadores.length})</span>
              <span class="grupo-status-pill grupo-status-${escapeHtml(g.estado_luz)}">${escapeHtml(estText)}</span>
            </div>
            <ol class="grupo-list-players">
              ${g.jugadores.map((j, idx) => `<li>${idx + 1}. ${escapeHtml(j.nombre_jugador)}</li>`).join("")}
            </ol>
          </button>`;
      })
      .join("");

    // Columna derecha: planilla unificada del grupo seleccionado
    let rightHtml = "";
    if (!grupoActivo) {
      rightHtml = `
        <div class="grupo-detail-panel" style="text-align:center;padding:42px 20px;">
          <p class="text-muted" style="margin:0;">Selecciona un grupo en la columna izquierda para abrir su planilla de partidos y posiciones.</p>
        </div>`;
    } else {
      const partidos = grupoActivo.partidos || [];
      const cerrados = partidos.filter((p) => p.estado === "TERMINADO").length;
      const setsHeaders = Array.from({ length: bo }, (_, i) => `<th>S${i + 1}</th>`).join("");
      const mesaOpts = Array.from({ length: maxMesas }, (_, i) => {
        const m = i + 1;
        return `<option value="${m}" ${grupoActivo.mesa_asignada === m ? "selected" : ""}>Mesa ${m}</option>`;
      }).join("");
      const arbOpts = arbs
        .map((a) => `<option value="${a.id}" ${grupoActivo.arbitro_asignado_id === a.id ? "selected" : ""}>${escapeHtml(a.nombre)}</option>`)
        .join("");

      const rowsHtml = partidos.length
        ? partidos
            .map((p) => {
              const j1Win = p.ganador_id && p.ganador_id === p.jugador1_id;
              const j2Win = p.ganador_id && p.ganador_id === p.jugador2_id;
              const inputsJ1 = Array.from({ length: bo }, (_, i) => {
                const s = (p.sets && p.sets[i]) || { p1: "" };
                return `<td><input type="text" inputmode="numeric" maxlength="2" class="sheet-set-input" data-pid="${p.id}" data-set-idx="${i}" data-slot="p1" value="${escapeHtml(s.p1)}" aria-label="${escapeHtml(p.jugador1_nombre)} Set ${i + 1}"></td>`;
              }).join("");
              const inputsJ2 = Array.from({ length: bo }, (_, i) => {
                const s = (p.sets && p.sets[i]) || { p2: "" };
                return `<td><input type="text" inputmode="numeric" maxlength="2" class="sheet-set-input" data-pid="${p.id}" data-set-idx="${i}" data-slot="p2" value="${escapeHtml(s.p2)}" aria-label="${escapeHtml(p.jugador2_nombre)} Set ${i + 1}"></td>`;
              }).join("");

              return `
                <tr class="match-row-top" data-match-row="${p.id}" data-slot="p1">
                  <td class="sheet-player-cell ${j1Win ? "is-winner" : ""}">
                    <span class="winner-trophy-slot">${j1Win ? '<span class="winner-trophy">🏆</span>' : ""}</span>${escapeHtml(p.jugador1_nombre)}
                  </td>
                  ${inputsJ1}
                  <td class="sheet-res-cell ${j1Win ? "is-winner" : ""}" data-res-pid="${p.id}" data-slot="p1">${p.sets_j1}</td>
                </tr>
                <tr class="match-row-bottom" data-match-row="${p.id}" data-slot="p2">
                  <td class="sheet-player-cell ${j2Win ? "is-winner" : ""}">
                    <span class="winner-trophy-slot">${j2Win ? '<span class="winner-trophy">🏆</span>' : ""}</span>${escapeHtml(p.jugador2_nombre)}
                  </td>
                  ${inputsJ2}
                  <td class="sheet-res-cell ${j2Win ? "is-winner" : ""}" data-res-pid="${p.id}" data-slot="p2">${p.sets_j2}</td>
                </tr>`;
            })
            .join("")
        : `<tr><td colspan="${bo + 2}" class="text-muted" style="padding:20px;">Agrega al menos 2 jugadores en este grupo para ver sus partidos automáticamente.</td></tr>`;

      rightHtml = `
        <div class="grupo-detail-panel" id="grupo-detail-active" data-grupo-num="${grupoActivo.grupo_numero}">
          <div class="grupo-detail-topbar">
            <div class="grupo-detail-heading">
              <span>⚔ ${escapeHtml(grupoActivo.titulo)}</span>
              <span class="grupo-status-pill grupo-status-${escapeHtml(grupoActivo.estado_luz)}">• ${escapeHtml(etiquetaEstadoGrupo(grupoActivo.estado_luz))}</span>
            </div>
            <button type="button" class="btn btn-cerrar-grupo" id="btn-cerrar-grupo">✕ CERRAR</button>
          </div>

          <div class="grupo-controls-bar">
            <div class="grupo-ctrl-field">
              <label for="grp-mesa-sel">MESA</label>
              <select id="grp-mesa-sel">
                <option value="">-- SIN MESA --</option>
                ${mesaOpts}
              </select>
            </div>
            <div class="grupo-ctrl-field">
              <label for="grp-arb-sel">ÁRBITRO</label>
              <select id="grp-arb-sel">
                <option value="">-- SIN ÁRBITRO --</option>
                ${arbOpts}
              </select>
            </div>
            <div class="btn-group">
              <button type="button" class="btn btn-grp-asignar" id="btn-grp-asignar">ASIGNAR</button>
              <button type="button" class="btn btn-grp-iniciar" id="btn-grp-iniciar">▶ INICIAR</button>
              <button type="button" class="btn btn-grp-finalizar" id="btn-grp-finalizar">FINALIZAR</button>
            </div>
          </div>

          <div class="grupo-sheet-wrap">
            <table class="grupo-sheet-table">
              <thead>
                <tr>
                  <th>JUGADOR</th>
                  ${setsHeaders}
                  <th class="col-resultado">RESULTADO</th>
                </tr>
              </thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>

          <div class="grupo-sheet-footer">
            <span class="grupo-closed-counter" id="grp-closed-counter">${cerrados} / ${partidos.length} PARTIDOS CERRADOS</span>
            <button type="button" class="btn btn-grp-finalizar" id="btn-grp-guardar-todo">GUARDAR RESULTADOS</button>
          </div>

          <div class="grupo-pos-card">
            <h4 class="grupo-pos-title">POSICIONES ${escapeHtml(grupoActivo.titulo)} (ITTF 3.7.5)</h4>
            <div class="table-wrap">
              <table class="responsive-cards">
                <thead>
                  <tr>
                    <th>POS</th>
                    <th>JUGADOR</th>
                    <th>PTS</th>
                    <th>SETS</th>
                    <th>TANTOS</th>
                  </tr>
                </thead>
                <tbody>
                  ${(grupoActivo.posiciones || [])
                    .map(
                      (pos) => `
                    <tr>
                      <td data-label="POS"><strong>${pos.puesto}°</strong></td>
                      <td data-label="JUGADOR" style="text-transform:uppercase;font-weight:700;">${escapeHtml(pos.nombre_jugador)}</td>
                      <td data-label="PTS"><strong class="text-success">${pos.puntos_tabla}</strong></td>
                      <td data-label="SETS">${pos.sets_favor}-${pos.sets_contra}</td>
                      <td data-label="TANTOS">${pos.tantos_favor}-${pos.tantos_contra}</td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>
          </div>
        </div>`;
    }

    wrap.innerHTML = `
      <div class="grupos-workspace">
        <aside class="grupos-sidebar-panel">
          <div class="grupos-sidebar-head">
            <span class="grupos-sidebar-title">GRUPOS</span>
          </div>
          <div class="grupos-cat-bar">
            <span>${escapeHtml(catLabel)}</span>
          </div>
          <div class="grupos-cards-list">${leftCardsHtml}</div>
        </aside>
        <div>${rightHtml}</div>
      </div>`;

    // Selección de grupo en barra izquierda
    wrap.querySelectorAll("[data-select-grupo]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.grupoSeleccionado = Number(btn.dataset.selectGrupo);
        renderGruposData(state.gruposCache);
      });
    });

    if (!grupoActivo) return;

    const detailEl = document.getElementById("grupo-detail-active");
    const partidos = grupoActivo.partidos || [];

    // Botón cerrar panel derecho
    const cerrarBtn = document.getElementById("btn-cerrar-grupo");
    if (cerrarBtn) {
      cerrarBtn.addEventListener("click", () => {
        state.grupoSeleccionado = null;
        renderGruposData(state.gruposCache);
      });
    }

    // Orden natural de teclado para ingresar partidos: por cada partido, S1(p1)->S1(p2)->S2(p1)->S2(p2)...
    const orderedInputs = [];
    partidos.forEach((p) => {
      for (let sIdx = 0; sIdx < bo; sIdx++) {
        const i1 = detailEl.querySelector(`.sheet-set-input[data-pid="${p.id}"][data-set-idx="${sIdx}"][data-slot="p1"]`);
        const i2 = detailEl.querySelector(`.sheet-set-input[data-pid="${p.id}"][data-set-idx="${sIdx}"][data-slot="p2"]`);
        if (i1) orderedInputs.push(i1);
        if (i2) orderedInputs.push(i2);
      }
    });

    function collectPartidosPayload() {
      return partidos.map((p) => {
        const sets = [];
        for (let i = 0; i < bo; i++) {
          const el1 = detailEl.querySelector(`.sheet-set-input[data-pid="${p.id}"][data-set-idx="${i}"][data-slot="p1"]`);
          const el2 = detailEl.querySelector(`.sheet-set-input[data-pid="${p.id}"][data-set-idx="${i}"][data-slot="p2"]`);
          const p1 = el1 ? el1.value.trim() : "";
          const p2 = el2 ? el2.value.trim() : "";
          if (p1 !== "" || p2 !== "") sets.push({ p1, p2 });
        }
        return { id: p.id, sets };
      });
    }

    function updateLiveScoresForMatch(pid) {
      const sets = [];
      for (let i = 0; i < bo; i++) {
        const el1 = detailEl.querySelector(`.sheet-set-input[data-pid="${pid}"][data-set-idx="${i}"][data-slot="p1"]`);
        const el2 = detailEl.querySelector(`.sheet-set-input[data-pid="${pid}"][data-set-idx="${i}"][data-slot="p2"]`);
        sets.push({ p1: el1 ? el1.value.trim() : "", p2: el2 ? el2.value.trim() : "" });
      }
      const { s1, s2, ganador, decisiveSetIdx } = calcularSetsLive(sets, bo);

      // Bloquear y limpiar sets restantes una vez que un jugador alcance los sets para ganar (ej: 3 en Bo5)
      for (let i = 0; i < bo; i++) {
        const el1 = detailEl.querySelector(`.sheet-set-input[data-pid="${pid}"][data-set-idx="${i}"][data-slot="p1"]`);
        const el2 = detailEl.querySelector(`.sheet-set-input[data-pid="${pid}"][data-set-idx="${i}"][data-slot="p2"]`);
        const locked = decisiveSetIdx !== -1 && i > decisiveSetIdx;
        [el1, el2].forEach((el) => {
          if (!el) return;
          if (locked) el.value = "";
          el.disabled = locked;
          el.classList.toggle("set-locked", locked);
        });
      }

      const r1 = detailEl.querySelector(`[data-res-pid="${pid}"][data-slot="p1"]`);
      const r2 = detailEl.querySelector(`[data-res-pid="${pid}"][data-slot="p2"]`);
      const row1 = detailEl.querySelector(`tr[data-match-row="${pid}"][data-slot="p1"]`);
      const row2 = detailEl.querySelector(`tr[data-match-row="${pid}"][data-slot="p2"]`);
      if (r1) { r1.textContent = String(s1); r1.classList.toggle("is-winner", ganador === 1); }
      if (r2) { r2.textContent = String(s2); r2.classList.toggle("is-winner", ganador === 2); }
      if (row1) {
        row1.querySelector(".winner-trophy-slot").innerHTML = ganador === 1 ? '<span class="winner-trophy">🏆</span>' : "";
      }
      if (row2) {
        row2.querySelector(".winner-trophy-slot").innerHTML = ganador === 2 ? '<span class="winner-trophy">🏆</span>' : "";
      }

      // Actualizar contador de partidos cerrados en vivo
      let closedLive = 0;
      partidos.forEach((m) => {
        const mSets = [];
        for (let i = 0; i < bo; i++) {
          const a = detailEl.querySelector(`.sheet-set-input[data-pid="${m.id}"][data-set-idx="${i}"][data-slot="p1"]`);
          const b = detailEl.querySelector(`.sheet-set-input[data-pid="${m.id}"][data-set-idx="${i}"][data-slot="p2"]`);
          mSets.push({ p1: a ? a.value.trim() : "", p2: b ? b.value.trim() : "" });
        }
        if (calcularSetsLive(mSets, bo).ganador !== 0) closedLive += 1;
      });
      const counterEl = document.getElementById("grp-closed-counter");
      if (counterEl) counterEl.textContent = `${closedLive} / ${partidos.length} PARTIDOS CERRADOS`;
    }

    // Aplicar bloqueos iniciales en partidos ya definidos (ej. 3-0 bloquea S4 y S5 al cargar)
    partidos.forEach((p) => updateLiveScoresForMatch(p.id));

    orderedInputs.forEach((inp, idx) => {
      inp.addEventListener("input", () => {
        const clean = inp.value.replace(/[^0-9]/g, "").slice(0, 2);
        inp.value = clean;
        const pid = Number(inp.dataset.pid);
        updateLiveScoresForMatch(pid);

        const partnerSlot = inp.dataset.slot === "p1" ? "p2" : "p1";
        const partnerEl = detailEl.querySelector(
          `.sheet-set-input[data-pid="${pid}"][data-set-idx="${inp.dataset.setIdx}"][data-slot="${partnerSlot}"]`
        );
        const partnerVal = partnerEl ? partnerEl.value.trim() : "";

        if (shouldAutoAdvanceSet(clean, partnerVal)) {
          focusNextEnabledInput(orderedInputs, idx);
        }
      });
      inp.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          focusNextEnabledInput(orderedInputs, idx);
        } else if (ev.key === "Backspace" && inp.value === "") {
          focusPrevEnabledInput(orderedInputs, idx);
        }
      });
    });

    async function enviarAccionGrupo(accion) {
      const mesaVal = document.getElementById("grp-mesa-sel").value;
      const arbVal = document.getElementById("grp-arb-sel").value;
      const payload = {
        accion,
        mesa: mesaVal ? Number(mesaVal) : null,
        arbitro_id: arbVal ? Number(arbVal) : null,
      };
      if (accion === "guardar" || accion === "finalizar") {
        payload.partidos = collectPartidosPayload();
      }
      try {
        const res = await apiFetch(
          `/api/torneos/${state.torneoId}/grupos/${grupoActivo.grupo_numero}/guardar/`,
          {
            method: "POST",
            body: JSON.stringify(payload),
          }
        );
        state.gruposCache = res;
        showToast(res.mensaje || "Grupo actualizado.", "success");
        renderGruposData(res);
      } catch (err) {
        showToast(err.message, "error");
      }
    }

    document.getElementById("btn-grp-asignar").addEventListener("click", () => enviarAccionGrupo("asignar"));
    document.getElementById("btn-grp-iniciar").addEventListener("click", () => enviarAccionGrupo("iniciar"));
    document.getElementById("btn-grp-finalizar").addEventListener("click", () => enviarAccionGrupo("finalizar"));
    document.getElementById("btn-grp-guardar-todo").addEventListener("click", () => enviarAccionGrupo("guardar"));
  }

  /* =========================================================================
     MÓDULO 3.5: CLASIFICACIÓN (1° Y 2° DE CADA GRUPO + SEMBRAR LLAVES)
     ========================================================================= */
  async function loadClasificacion() {
    const wrap = document.getElementById("clasificacion-wrap");
    const badge = document.getElementById("clasif-total-badge");
    if (!wrap) return;
    if (!state.torneoId) {
      if (badge) badge.textContent = "0 CLASIFICADOS";
      wrap.innerHTML = '<p class="text-muted">Selecciona un torneo primero.</p>';
      return;
    }
    try {
      const data = await apiFetch(`/api/torneos/${state.torneoId}/clasificacion/`);
      if (badge) badge.textContent = `${data.total_clasificados} CLASIFICADOS`;
      const filas = data.filas || [];
      if (!filas.length) {
        wrap.innerHTML = '<p class="text-muted">No hay grupos configurados en este torneo.</p>';
        return;
      }
      wrap.innerHTML = `
        <div class="clasif-table-wrap">
          <table class="clasif-table responsive-cards">
            <thead>
              <tr>
                <th>GRUPO</th>
                <th>1° LUGAR</th>
                <th>2° LUGAR</th>
              </tr>
            </thead>
            <tbody>
              ${filas
                .map(
                  (f) => `
                <tr>
                  <td data-label="GRUPO" class="clasif-col-grupo">${escapeHtml(f.titulo)}</td>
                  <td data-label="1° LUGAR" class="${f.primero ? "clasif-p1" : "clasif-pending"}">${escapeHtml(f.primero || "POR DEFINIR")}</td>
                  <td data-label="2° LUGAR" class="${f.segundo ? "clasif-p2" : "clasif-pending"}">${escapeHtml(f.segundo || "POR DEFINIR")}</td>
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

  /* =========================================================================
     MÓDULO 4: LLAVES ITTF, PODIO Y COMPARTIR EN REDES
     ========================================================================= */
  async function loadLlaves() {
    const wrap = document.getElementById("llaves-wrap");
    if (!wrap) return;
    if (!state.torneoId) {
      wrap.innerHTML = '<p class="text-muted">Selecciona un torneo primero.</p>';
      return;
    }
    try {
      const data = await apiFetch(`/api/torneos/${state.torneoId}/llaves/`);
      renderLlavesData(data);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  function renderPodioConRedes(torneoNombre, podio) {
    const wrap = document.getElementById("podio-panel-wrap");
    if (!wrap) return;
    if (!podio || (!podio.oro && !podio.plata && !podio.bronce_1)) {
      wrap.innerHTML = "";
      return;
    }
    const texto = `🏓 Podio Oficial — ${torneoNombre}\n🥇 1°: ${podio.oro || "-"}\n🥈 2°: ${podio.plata || "-"}\n🥉 3°: ${podio.bronce_1 || "-"}${podio.bronce_2 ? ` / ${podio.bronce_2}` : ""}\n#ZonaCero #TenisDeMesa`;
    const encoded = encodeURIComponent(texto);
    wrap.innerHTML = `
      <div class="card">
        <div class="podium-grid" style="margin-top:0;">
          <div class="podium-item podium-oro"><div class="stat-label">🥇 1° Lugar</div><div class="stat-value">${escapeHtml(podio.oro || "-")}</div></div>
          <div class="podium-item podium-plata"><div class="stat-label">🥈 2° Lugar</div><div class="stat-value">${escapeHtml(podio.plata || "-")}</div></div>
          <div class="podium-item podium-bronce"><div class="stat-label">🥉 3° Lugar</div><div class="stat-value">${escapeHtml(podio.bronce_1 || "-")}</div></div>
          ${podio.bronce_2 ? `<div class="podium-item podium-bronce"><div class="stat-label">🥉 3° Lugar</div><div class="stat-value">${escapeHtml(podio.bronce_2)}</div></div>` : ""}
        </div>
        <div class="btn-group" style="margin-top:12px;">
          <a class="btn btn-sm btn-success" target="_blank" rel="noopener" href="https://wa.me/?text=${encoded}">Compartir en WhatsApp</a>
          <a class="btn btn-sm btn-primary" target="_blank" rel="noopener" href="https://twitter.com/intent/tweet?text=${encoded}">Compartir en X</a>
          <button type="button" class="btn btn-sm" id="btn-copiar-podio">Copiar Podio</button>
        </div>
      </div>`;
    const cpBtn = document.getElementById("btn-copiar-podio");
    if (cpBtn) {
      cpBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(texto);
          showToast("Podio copiado al portapapeles.", "success");
        } catch (_) {
          showToast("No se pudo copiar automáticamente.", "error");
        }
      });
    }
  }

  function renderLlavesData(data) {
    const wrap = document.getElementById("llaves-wrap");
    if (!wrap) return;
    renderPodioConRedes(data.torneo_nombre || "Torneo", data.podio);
    const rondas = data.rondas || [];
    const bo = data.mejor_de_sets || 5;
    const setsParaGanar = Math.floor(bo / 2) + 1;
    const maxMesas = data.cantidad_mesas || 30;
    const arbs = data.arbitros || [];

    if (!rondas.length) {
      wrap.innerHTML = '<p class="text-muted">Aún no se han generado llaves eliminatorias. Ve a <strong>Clasificación</strong> y presiona "Sembrar Llaves" (o usa el botón superior).</p>';
      return;
    }

    const renderMatchCard = (p) => {
      const editable = !p.es_bye && p.jugador1_id && p.jugador2_id;
      const nextAttr = p.siguiente_partido_id ? `data-next-id="${p.siguiente_partido_id}"` : "";
      return `
        <div class="match-card ${p.estado === "TERMINADO" ? "winner-done" : ""}" data-partido-llave="${p.id}" data-bracket-id="${p.id}" ${nextAttr}>
          <div class="match-player ${p.ganador_id && p.ganador_id === p.jugador1_id ? "is-winner" : ""}">
            <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding-right:8px;">
              ${p.seed_j1 ? `<small class="text-muted">[${p.seed_j1}]</small> ` : ""}${escapeHtml(p.jugador1_nombre)}
            </span>
            ${
              editable
                ? `<input type="text" inputmode="numeric" maxlength="1" class="llave-set-input pl-s1" value="${p.sets_j1}" placeholder="0" title="Sets ganados (0-${setsParaGanar})" aria-label="Sets ${escapeHtml(p.jugador1_nombre)}">`
                : `<strong>${p.es_bye ? "BYE" : p.sets_j1}</strong>`
            }
          </div>
          <div class="match-player ${p.ganador_id && p.ganador_id === p.jugador2_id ? "is-winner" : ""}">
            <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding-right:8px;">
              ${p.seed_j2 ? `<small class="text-muted">[${p.seed_j2}]</small> ` : ""}${escapeHtml(p.jugador2_nombre)}
            </span>
            ${
              editable
                ? `<input type="text" inputmode="numeric" maxlength="1" class="llave-set-input pl-s2" value="${p.sets_j2}" placeholder="0" title="Sets ganados (0-${setsParaGanar})" aria-label="Sets ${escapeHtml(p.jugador2_nombre)}">`
                : `<strong>${p.es_bye ? "BYE" : p.sets_j2}</strong>`
            }
          </div>
          ${
            editable
              ? `<div class="llave-meta-bar">
                   <input type="number" min="1" max="${maxMesas}" class="pl-mesa" value="${p.mesa || ""}" placeholder="M#" title="Mesa">
                   <select class="pl-arb" title="Árbitro">
                     <option value="">Árb.</option>
                     ${arbs.map((a) => `<option value="${a.id}" ${p.arbitro_id === a.id ? "selected" : ""}>${escapeHtml(a.nombre)}</option>`).join("")}
                   </select>
                   <button type="button" class="btn btn-sm btn-primary btn-guardar-pl">OK</button>
                 </div>`
              : `<div class="text-muted" style="font-size:0.68rem;margin-top:3px;">${p.es_bye ? "BYE" : "Por definir"}</div>`
          }
          ${p.elo_aplicado ? '<div class="text-success" style="font-size:0.66rem;margin-top:2px;font-weight:700;">ELO ✓</div>' : ""}
        </div>`;
    };

    let html = '<div class="bracket-scroll"><div class="bracket-stage" id="panel-bracket-stage"><svg class="bracket-svg-layer" aria-hidden="true"></svg>';
    rondas.forEach((r) => {
      html += `
        <div class="bracket-col">
          <div class="bracket-col-title">
            <span>${escapeHtml(r.ronda_nombre)}</span>
            <small>${r.partidos.length}</small>
          </div>
          <div class="bracket-col-matches">
            ${r.partidos.map((p) => renderMatchCard(p)).join("")}
          </div>
        </div>`;
    });
    if (data.tercer_lugar) {
      html += `
        <div class="bracket-col">
          <div class="bracket-col-title"><span>3er Lugar</span></div>
          <div class="bracket-col-matches">${renderMatchCard(data.tercer_lugar)}</div>
        </div>`;
    }
    html += "</div></div>";
    wrap.innerHTML = html;

    wrap.querySelectorAll("[data-partido-llave]").forEach((card) => {
      const btn = card.querySelector(".btn-guardar-pl");
      if (!btn) return;
      const s1Inp = card.querySelector(".pl-s1");
      const s2Inp = card.querySelector(".pl-s2");

      async function guardarLlave() {
        const pid = Number(card.dataset.partidoLlave);
        const payload = {
          sets_j1: s1Inp.value === "" ? 0 : Number(s1Inp.value),
          sets_j2: s2Inp.value === "" ? 0 : Number(s2Inp.value),
          mesa: card.querySelector(".pl-mesa").value ? Number(card.querySelector(".pl-mesa").value) : null,
          arbitro_id: card.querySelector(".pl-arb").value ? Number(card.querySelector(".pl-arb").value) : null,
        };
        try {
          const res = await apiFetch(`/api/torneos/${state.torneoId}/llaves/partidos/${pid}/`, {
            method: "POST",
            body: JSON.stringify(payload),
          });
          showToast(res.elo_aplicado_ahora ? "Sets guardados y ELO puntuado." : "Sets de llave actualizados.", "success");
          loadLlaves();
        } catch (err) {
          showToast(err.message, "error");
        }
      }

      [s1Inp, s2Inp].forEach((inp, i) => {
        inp.addEventListener("input", () => {
          const digit = inp.value.replace(/[^0-9]/g, "").slice(0, 1);
          if (digit !== "" && Number(digit) > setsParaGanar) {
            inp.value = String(setsParaGanar);
          } else {
            inp.value = digit;
          }
          if (inp.value !== "" && i === 0) {
            s2Inp.focus();
            s2Inp.select();
          }
        });
        inp.addEventListener("keydown", (ev) => {
          if (ev.key === "Enter") {
            ev.preventDefault();
            if (i === 0) {
              s2Inp.focus();
              s2Inp.select();
            } else {
              guardarLlave();
            }
          }
        });
      });

      btn.addEventListener("click", guardarLlave);
    });

    const stage = document.getElementById("panel-bracket-stage");
    requestAnimationFrame(() => drawBracketConnectors(stage));
    window.onresize = () => drawBracketConnectors(document.getElementById("panel-bracket-stage"));
  }

  /* =========================================================================
     MÓDULO 5: MESAS Y LUCES POR GRUPO
     ========================================================================= */
  async function loadMesas() {
    const lucesWrap = document.getElementById("luces-grupos-wrap");
    const mesasWrap = document.getElementById("mesas-grid-wrap");
    if (!lucesWrap || !mesasWrap || !state.torneoId) return;
    try {
      const res = await apiFetch(`/api/torneos/${state.torneoId}/mesas/`);
      lucesWrap.innerHTML = (res.luces_grupos || []).length
        ? res.luces_grupos
            .map(
              (g) => `
            <span class="badge badge-archivado">
              <span class="light-dot light-${escapeHtml(g.estado_luz)}"></span>
              ${escapeHtml(g.titulo)}: ${g.terminados}/${g.total}
            </span>`
            )
            .join("")
        : '<span class="text-muted">Sin grupos activos.</span>';

      mesasWrap.innerHTML = (res.mesas || [])
        .map(
          (m) => `
        <div class="mesa-card mesa-${escapeHtml(m.estado)}">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>Mesa ${m.mesa}</strong>
            <span class="badge badge-${m.estado === "LIBRE" ? "activo" : m.estado === "EN_JUEGO" ? "proceso" : "archivado"}">${escapeHtml(m.estado)}</span>
          </div>
          ${
            m.partido_actual
              ? `<div style="margin-top:8px;font-size:0.86rem;">
                   <div class="text-primary">${escapeHtml(m.partido_actual.origen)}</div>
                   <div>${escapeHtml(m.partido_actual.j1)} vs ${escapeHtml(m.partido_actual.j2)}</div>
                   <div class="text-muted">Sets: ${escapeHtml(m.partido_actual.marcador)}</div>
                 </div>`
              : '<div class="text-muted" style="margin-top:8px;font-size:0.84rem;">Disponible para asignar</div>'
          }
          <div class="text-muted" style="font-size:0.76rem;margin-top:6px;">En cola: ${m.en_cola}</div>
        </div>`
        )
        .join("");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  /* =========================================================================
     MÓDULO 6: CAJA ($5.000 CLP)
     ========================================================================= */
  async function loadCaja() {
    if (!state.torneoId || !state.esAdmin) return;
    try {
      const data = await apiFetch(`/api/torneos/${state.torneoId}/caja/`);
      const r = data.resumen;
      const cuotaInp = document.getElementById("caja-cuota-input");
      if (cuotaInp) cuotaInp.value = String(r.cuota_inscripcion);

      const statsWrap = document.getElementById("caja-stats-wrap");
      if (statsWrap) {
        statsWrap.innerHTML = `
          <div class="stat-card"><div class="stat-label">Recaudado</div><div class="stat-value text-success">${formatCLP(r.recaudado_total)}</div><div class="text-muted" style="font-size:0.78rem;">Efec: ${r.cantidad_efectivo} | Transf: ${r.cantidad_transferencia}</div></div>
          <div class="stat-card"><div class="stat-label">Por Cobrar</div><div class="stat-value text-warning">${formatCLP(r.por_cobrar)}</div><div class="text-muted" style="font-size:0.78rem;">Pend: ${r.cantidad_pendiente} | Por asig: ${r.cantidad_por_asignar}</div></div>
          <div class="stat-card"><div class="stat-label">Premios / Egresos</div><div class="stat-value text-danger">${formatCLP(r.total_premios + r.total_egresos)}</div><div class="text-muted" style="font-size:0.78rem;">Becados: ${r.cantidad_becados}</div></div>
          <div class="stat-card"><div class="stat-label">Saldo / Proyección</div><div class="stat-value text-primary">${formatCLP(r.saldo)}</div><div class="text-muted" style="font-size:0.78rem;">Proyección: ${formatCLP(r.proyeccion)}</div></div>`;
      }

      const movsWrap = document.getElementById("caja-movs-wrap");
      if (movsWrap) {
        const movs = data.movimientos || [];
        movsWrap.innerHTML = movs.length
          ? `<table class="responsive-cards"><thead><tr><th>Tipo</th><th>Concepto</th><th>Monto</th><th></th></tr></thead><tbody>
              ${movs
                .map(
                  (m) => `<tr>
                    <td data-label="Tipo">${escapeHtml(m.tipo_display)}</td>
                    <td data-label="Concepto">${escapeHtml(m.concepto)}</td>
                    <td data-label="Monto">${formatCLP(m.monto)}</td>
                    <td data-label="Acción"><button type="button" class="btn btn-sm btn-danger" data-del-mov="${m.id}">X</button></td>
                  </tr>`
                )
                .join("")}</tbody></table>`
          : '<p class="text-muted">Sin movimientos adicionales.</p>';

        movsWrap.querySelectorAll("[data-del-mov]").forEach((b) =>
          b.addEventListener("click", async () => {
            try {
              await apiFetch(`/api/torneos/${state.torneoId}/caja/movimientos/${b.dataset.delMov}/`, { method: "DELETE" });
              loadCaja();
            } catch (err) {
              showToast(err.message, "error");
            }
          })
        );
      }

      const insWrap = document.getElementById("caja-inscritos-wrap");
      if (insWrap) {
        const ins = data.inscritos || [];
        insWrap.innerHTML = ins.length
          ? `<table class="responsive-cards"><thead><tr><th>Jugador</th><th>Estado</th><th>Efectivo</th></tr></thead><tbody>
              ${ins
                .map(
                  (i) => `<tr>
                    <td data-label="Jugador">${escapeHtml(i.nombre_jugador)}</td>
                    <td data-label="Estado"><span class="badge badge-${i.estado_pago.toLowerCase().replace("_", "-")}">${escapeHtml(i.estado_pago_display)}</span></td>
                    <td data-label="Monto">${formatCLP(i.monto_efectivo)}</td>
                  </tr>`
                )
                .join("")}</tbody></table>`
          : '<p class="text-muted">Sin inscritos.</p>';
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  /* =========================================================================
     MÓDULO 7: HISTORIAL DE ARCHIVADOS
     ========================================================================= */
  async function loadHistorial() {
    const wrap = document.getElementById("historial-list-wrap");
    if (!wrap) return;
    try {
      const res = await apiFetch("/api/historial/");
      const list = res.historial || [];
      if (!list.length) {
        wrap.innerHTML = '<p class="text-muted">No hay torneos archivados aún.</p>';
        return;
      }
      wrap.innerHTML = `
        <table class="responsive-cards">
          <thead><tr><th>Fecha</th><th>Torneo</th><th>Podio</th><th>Caja (Saldo)</th><th>Acciones</th></tr></thead>
          <tbody>
            ${list
              .map(
                (t) => `<tr>
                  <td data-label="Fecha">${escapeHtml(t.fecha)}</td>
                  <td data-label="Torneo"><strong>${escapeHtml(t.nombre)}</strong><br><small class="text-muted">${escapeHtml(t.institucion)} • ${escapeHtml(t.categoria)}</small></td>
                  <td data-label="Podio">🥇 ${escapeHtml(t.podio.oro || "-")}<br>🥈 ${escapeHtml(t.podio.plata || "-")}</td>
                  <td data-label="Saldo">${formatCLP(t.caja.saldo)}</td>
                  <td data-label="Acciones">
                    <div class="btn-group">
                      <button type="button" class="btn btn-sm btn-primary" data-hist-ver="${t.id}">Detalle</button>
                      <button type="button" class="btn btn-sm btn-danger" data-hist-del="${t.id}">Borrar</button>
                    </div>
                  </td>
                </tr>`
              )
              .join("")}
          </tbody>
        </table>`;

      wrap.querySelectorAll("[data-hist-ver]").forEach((b) =>
        b.addEventListener("click", async () => {
          try {
            const det = await apiFetch(`/api/historial/${b.dataset.histVer}/`);
            const card = document.getElementById("historial-detalle-card");
            const title = document.getElementById("historial-detalle-title");
            const body = document.getElementById("historial-detalle-wrap");
            card.style.display = "block";
            title.textContent = `${det.torneo.nombre} (${det.torneo.categoria})`;
            body.innerHTML = `
              <div class="grid-3" style="margin-bottom:12px;">
                <div class="stat-card"><div class="stat-label">Podio</div><div>🥇 ${escapeHtml(det.torneo.podio.oro || "-")}<br>🥈 ${escapeHtml(det.torneo.podio.plata || "-")}<br>🥉 ${escapeHtml(det.torneo.podio.bronce_1 || "-")}</div></div>
                <div class="stat-card"><div class="stat-label">Caja</div><div>Recaudado: ${formatCLP(det.caja.recaudado_total)}<br>Premios: ${formatCLP(det.caja.total_premios)}<br><strong>Saldo: ${formatCLP(det.caja.saldo)}</strong></div></div>
                <div class="stat-card"><div class="stat-label">Participación</div><div>Inscritos: ${det.inscritos.length}<br>Grupos: ${(det.grupos.grupos || []).length}<br>Rondas Llave: ${(det.llaves.rondas || []).length}</div></div>
              </div>`;
          } catch (err) {
            showToast(err.message, "error");
          }
        })
      );
      wrap.querySelectorAll("[data-hist-del]").forEach((b) =>
        b.addEventListener("click", async () => {
          if (!confirm("¿Borrar torneo archivado? Se revertirá automáticamente su impacto en ELO.")) return;
          try {
            const r = await apiFetch(`/api/historial/${b.dataset.histDel}/borrar/`, { method: "DELETE" });
            showToast(r.mensaje, "success");
            loadHistorial();
          } catch (err) {
            showToast(err.message, "error");
          }
        })
      );
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  /* =========================================================================
     MÓDULO 8: RANKING ELO
     ========================================================================= */
  async function loadEloRanking() {
    const instSel = document.getElementById("elo-filter-inst");
    const catSel = document.getElementById("elo-filter-cat");
    const wrap = document.getElementById("elo-ranking-wrap");
    if (!wrap) return;
    const params = new URLSearchParams();
    if (instSel && instSel.value) params.set("institucion", instSel.value);
    if (catSel && catSel.value) params.set("categoria", catSel.value);

    try {
      const res = await apiFetch(`/api/elo/ranking/?${params.toString()}`);
      if (instSel) {
        const cur = instSel.value || res.filtro.institucion || "";
        instSel.innerHTML = '<option value="">Todas</option>' +
          (res.instituciones || []).map((x) => `<option value="${escapeHtml(x)}">${escapeHtml(x)}</option>`).join("");
        instSel.value = cur;
      }
      if (catSel) {
        const cur = catSel.value || "";
        catSel.innerHTML = '<option value="">Todas</option>' +
          (res.categorias || []).map((x) => `<option value="${escapeHtml(x)}">${escapeHtml(x)}</option>`).join("");
        catSel.value = cur;
      }
      const list = res.ranking || [];
      if (!list.length) {
        wrap.innerHTML = '<p class="text-muted">Sin perfiles ELO registrados para el filtro actual.</p>';
        return;
      }
      wrap.innerHTML = `
        <table class="responsive-cards">
          <thead><tr><th>#</th><th>Jugador</th><th>Institución / Cat.</th><th>ELO</th><th>PJ (V-D)</th><th>Acciones</th></tr></thead>
          <tbody>
            ${list
              .map(
                (p, idx) => `<tr>
                  <td data-label="#">${idx + 1}</td>
                  <td data-label="Jugador"><strong>${escapeHtml(p.jugador_nombre)}</strong><br><small class="text-muted">${escapeHtml(p.club || "")}</small></td>
                  <td data-label="Cat.">${escapeHtml(p.institucion)} / ${escapeHtml(p.categoria)}</td>
                  <td data-label="ELO"><strong class="text-primary">${p.elo_actual}</strong> <small class="text-muted">(máx ${p.max_elo})</small></td>
                  <td data-label="Record">${p.partidos_jugados} (${p.victorias}-${p.derrotas})</td>
                  <td data-label="Acciones">
                    <div class="btn-group">
                      <button type="button" class="btn btn-sm" data-elo-hist="${p.id}">Historial</button>
                      <button type="button" class="btn btn-sm btn-warning" data-elo-adj="${p.id}" data-elo-nom="${escapeHtml(p.jugador_nombre)}">Ajustar</button>
                    </div>
                  </td>
                </tr>`
              )
              .join("")}
          </tbody>
        </table>`;

      wrap.querySelectorAll("[data-elo-hist]").forEach((b) =>
        b.addEventListener("click", async () => {
          try {
            const h = await apiFetch(`/api/elo/perfil/${b.dataset.eloHist}/historial/`);
            const card = document.getElementById("elo-historial-card");
            document.getElementById("elo-hist-title").textContent = `Historial ELO — ${h.perfil.jugador_nombre}`;
            card.style.display = "block";
            document.getElementById("elo-hist-wrap").innerHTML = `
              <table class="responsive-cards">
                <thead><tr><th>Tipo</th><th>Torneo / Motivo</th><th>Rival</th><th>Variación</th><th>Nuevo</th></tr></thead>
                <tbody>
                  ${(h.historial || [])
                    .map(
                      (e) => `<tr>
                        <td data-label="Tipo">${escapeHtml(e.tipo_display)}</td>
                        <td data-label="Motivo">${escapeHtml(e.torneo_nombre || e.motivo)}</td>
                        <td data-label="Rival">${escapeHtml(e.rival_nombre || "-")}</td>
                        <td data-label="Delta"><strong class="${e.delta >= 0 ? "text-success" : "text-danger"}">${e.delta >= 0 ? "+" : ""}${e.delta}</strong>${e.revertido ? " (Rev)" : ""}</td>
                        <td data-label="Nuevo">${e.elo_nuevo}</td>
                      </tr>`
                    )
                    .join("")}
                </tbody>
              </table>`;
          } catch (err) {
            showToast(err.message, "error");
          }
        })
      );

      wrap.querySelectorAll("[data-elo-adj]").forEach((b) =>
        b.addEventListener("click", async () => {
          const deltaStr = prompt(`Ajuste manual (+/- puntos) para ${b.dataset.eloNom} (piso 600):`, "0");
          if (deltaStr === null) return;
          const motivo = prompt("Motivo del ajuste manual:", "Ajuste administrativo") || "Ajuste manual";
          try {
            const r = await apiFetch(`/api/elo/perfil/${b.dataset.eloAdj}/ajuste/`, {
              method: "POST",
              body: JSON.stringify({ modo: "delta", valor: Number(deltaStr), motivo }),
            });
            showToast(r.mensaje, "success");
            loadEloRanking();
          } catch (err) {
            showToast(err.message, "error");
          }
        })
      );
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  /* =========================================================================
     MÓDULO 9: ADMINISTRACIÓN (Staff, Chat, Conectados, JSON, Reseteo)
     ========================================================================= */
  async function loadStaff() {
    const wrap = document.getElementById("staff-list-wrap");
    if (!wrap) return;
    try {
      const res = await apiFetch("/api/admin/staff/");
      const list = res.usuarios || [];
      wrap.innerHTML = list.length
        ? `<table class="responsive-cards">
            <thead><tr><th>Usuario</th><th>Rol / Inst.</th><th>RUT / Banco</th><th>Acción</th></tr></thead>
            <tbody>
              ${list
                .map(
                  (u) => `<tr>
                    <td data-label="Usuario"><strong>${escapeHtml(u.nombre_completo)}</strong><br><small class="text-muted">@${escapeHtml(u.username)}</small></td>
                    <td data-label="Rol">${escapeHtml(u.rol_display)}<br><small class="text-muted">${escapeHtml(u.institucion || "-")}</small></td>
                    <td data-label="Datos">${escapeHtml(u.rut || "-")}<br><small class="text-muted">${escapeHtml(u.banco || "")} ${escapeHtml(u.numero_cuenta || "")}</small></td>
                    <td data-label="Acción"><button type="button" class="btn btn-sm btn-danger" data-del-staff="${u.id}">Eliminar</button></td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>`
        : '<p class="text-muted">Sin usuarios registrados.</p>';

      wrap.querySelectorAll("[data-del-staff]").forEach((b) =>
        b.addEventListener("click", async () => {
          if (!confirm("¿Eliminar o desactivar este usuario?")) return;
          try {
            const r = await apiFetch(`/api/admin/staff/${b.dataset.delStaff}/`, { method: "DELETE" });
            showToast(r.mensaje, "success");
            loadStaff();
          } catch (err) {
            showToast(err.message, "error");
          }
        })
      );
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function loadChat() {
    const box = document.getElementById("chat-box");
    if (!box) return;
    try {
      const res = await apiFetch("/api/admin/chat/");
      const msgs = res.mensajes || [];
      box.innerHTML = msgs.length
        ? msgs
            .map(
              (m) => `<div class="chat-msg">
                <div style="display:flex;justify-content:space-between;font-size:0.78rem;color:#93a4be;">
                  <strong>${escapeHtml(m.autor)} (${escapeHtml(m.institucion)})</strong>
                  <span>${new Date(m.creado_en).toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" })}</span>
                </div>
                <div style="margin-top:4px;font-size:0.9rem;">${escapeHtml(m.contenido)}</div>
              </div>`
            )
            .join("")
        : '<p class="text-muted" style="margin:0;">Sin mensajes todavía.</p>';
      box.scrollTop = box.scrollHeight;
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function loadOnline() {
    const wrap = document.getElementById("online-list-wrap");
    if (!wrap) return;
    try {
      const res = await apiFetch("/api/admin/conectados/");
      const list = res.conectados || [];
      wrap.innerHTML = list.length
        ? `<div class="btn-group">${list
            .map((u) => `<span class="badge badge-activo">${escapeHtml(u.nombre)} (${escapeHtml(u.rol)})</span>`)
            .join("")}</div>`
        : '<p class="text-muted">Sin actividad reciente.</p>';
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  /* =========================================================================
     Listeners globales e inicialización
     ========================================================================= */
  document.addEventListener("DOMContentLoaded", () => {
    const fechaInput = document.getElementById("t-fecha");
    if (fechaInput && !fechaInput.value) {
      fechaInput.value = new Date().toISOString().slice(0, 10);
    }

    // Navegación escritorio y móvil
    document.querySelectorAll(".nav-btn, .mob-nav-btn, .mob-drawer-btn").forEach((btn) => {
      if (btn.dataset.module) {
        btn.addEventListener("click", () => switchModule(btn.dataset.module));
      }
    });
    const drawerBtn = document.getElementById("btn-mobile-drawer");
    const closeDrawerBtn = document.getElementById("btn-close-mobile-drawer");
    const backdropEl = document.getElementById("mobile-drawer-backdrop");
    function setDrawerOpen(isOpen) {
      const dr = document.getElementById("mobile-drawer");
      if (dr) dr.classList.toggle("open", isOpen);
      if (backdropEl) backdropEl.classList.toggle("open", isOpen);
    }
    if (drawerBtn) {
      drawerBtn.addEventListener("click", () => {
        const dr = document.getElementById("mobile-drawer");
        setDrawerOpen(!(dr && dr.classList.contains("open")));
      });
    }
    if (closeDrawerBtn) closeDrawerBtn.addEventListener("click", () => setDrawerOpen(false));
    if (backdropEl) backdropEl.addEventListener("click", () => setDrawerOpen(false));

    // Cambio de torneo activo (escritorio, barra móvil superior y drawer)
    ["global-torneo-select", "mobile-torneo-select", "mobile-top-torneo-select"].forEach((id) => {
      const sel = document.getElementById(id);
      if (sel) {
        sel.addEventListener("change", () => {
          state.torneoId = sel.value ? Number(sel.value) : null;
          state.gruposCache = null;
          state.grupoSeleccionado = null;
          syncTorneoSelectors();
          cargarModuloActual();
        });
      }
    });

    // Formulario Torneo
    const formTorneo = document.getElementById("form-torneo");
    if (formTorneo) {
      formTorneo.addEventListener("submit", async (e) => {
        e.preventDefault();
        const tid = document.getElementById("t-id").value;
        const payload = {
          institucion: document.getElementById("t-institucion").value,
          nombre: document.getElementById("t-nombre").value,
          categoria: document.getElementById("t-categoria").value,
          juez: document.getElementById("t-juez").value,
          fecha: document.getElementById("t-fecha").value,
          mejor_de_sets: Number(document.getElementById("t-sets").value),
          cantidad_mesas: Number(document.getElementById("t-mesas").value),
          cantidad_grupos: Number(document.getElementById("t-grupos").value),
          modo: document.getElementById("t-modo").value,
          cuota_inscripcion: Number(document.getElementById("t-cuota").value),
        };
        try {
          const res = await apiFetch(tid ? `/api/torneos/${tid}/` : "/api/torneos/", {
            method: tid ? "PATCH" : "POST",
            body: JSON.stringify(payload),
          });
          state.torneoId = res.torneo.id;
          formTorneo.reset();
          document.getElementById("t-id").value = "";
          document.getElementById("t-institucion").value = state.miInstitucion;
          document.getElementById("t-fecha").value = new Date().toISOString().slice(0, 10);
          document.getElementById("torneo-form-title").textContent = "Crear / Editar Torneo";
          showToast("Torneo guardado correctamente.", "success");
          loadTorneos();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }

    const resetTorneoBtn = document.getElementById("btn-torneo-reset-form");
    if (resetTorneoBtn) {
      resetTorneoBtn.addEventListener("click", () => {
        formTorneo.reset();
        document.getElementById("t-id").value = "";
        document.getElementById("t-institucion").value = state.miInstitucion;
        document.getElementById("t-fecha").value = new Date().toISOString().slice(0, 10);
        document.getElementById("torneo-form-title").textContent = "Crear / Editar Torneo";
      });
    }

    const reloadTorneosBtn = document.getElementById("btn-reload-torneos");
    if (reloadTorneosBtn) reloadTorneosBtn.addEventListener("click", loadTorneos);

    const permBtn = document.getElementById("btn-guardar-permisos");
    if (permBtn) {
      permBtn.addEventListener("click", async () => {
        if (!state.torneoId) return;
        const admSel = document.getElementById("perm-admins-select");
        const arbSel = document.getElementById("perm-arbitros-select");
        const admins_compartidos = Array.from(admSel.selectedOptions).map((o) => Number(o.value));
        const arbitros_asignados = Array.from(arbSel.selectedOptions).map((o) => Number(o.value));
        try {
          await apiFetch(`/api/torneos/${state.torneoId}/permisos/`, {
            method: "POST",
            body: JSON.stringify({ admins_compartidos, arbitros_asignados }),
          });
          showToast("Permisos y árbitros actualizados.", "success");
          loadTorneos();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }

    // Flujo rápido por teclado en Inscripciones: Enter avanza jugador -> club -> pago -> grupo -> registrar
    const formIns = document.getElementById("form-inscripcion-rapida");
    if (formIns) {
      const seq = [
        document.getElementById("ins-jugador"),
        document.getElementById("ins-club"),
        document.getElementById("ins-pago"),
        document.getElementById("ins-grupo"),
      ];
      seq.forEach((el, idx) => {
        el.addEventListener("keydown", (ev) => {
          if (ev.key === "Enter" && idx < seq.length - 1) {
            ev.preventDefault();
            seq[idx + 1].focus();
          }
        });
      });

      formIns.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!state.torneoId) {
          showToast("Crea o selecciona un torneo primero.", "error");
          return;
        }
        const payload = {
          nombre_jugador: seq[0].value.trim(),
          club: seq[1].value.trim(),
          estado_pago: seq[2].value,
          grupo_numero: seq[3].value ? Number(seq[3].value) : null,
        };
        try {
          await apiFetch(`/api/torneos/${state.torneoId}/inscripciones/`, {
            method: "POST",
            body: JSON.stringify(payload),
          });
          seq[0].value = "";
          seq[1].value = "";
          seq[3].value = "";
          seq[0].focus();
          showToast("Jugador inscrito.", "success");
          loadInscripciones();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }

    // Botones Grupos / TCT
    const genPartBtn = document.getElementById("btn-generar-partidos");
    if (genPartBtn) {
      genPartBtn.addEventListener("click", async () => {
        if (!state.torneoId) return;
        try {
          const res = await apiFetch(`/api/torneos/${state.torneoId}/grupos/generar/`, {
            method: "POST",
            body: JSON.stringify({}),
          });
          showToast(`Se generaron ${res.creados} partidos nuevos.`, "success");
          loadGrupos();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }
    const modoTctBtn = document.getElementById("btn-modo-tct");
    if (modoTctBtn) {
      modoTctBtn.addEventListener("click", async () => {
        if (!state.torneoId) return;
        try {
          const res = await apiFetch(`/api/torneos/${state.torneoId}/grupos/generar/`, {
            method: "POST",
            body: JSON.stringify({ modo: "TODOS_CONTRA_TODOS" }),
          });
          showToast(`Modo Todos contra Todos activo (${res.creados} partidos).`, "success");
          loadGrupos();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }

    // Botón Sembrar Llaves desde Clasificación (genera llaves ITTF y abre Llaves)
    const clasifSembrarBtn = document.getElementById("btn-clasif-sembrar");
    if (clasifSembrarBtn) {
      clasifSembrarBtn.addEventListener("click", async () => {
        if (!state.torneoId) {
          showToast("Selecciona un torneo primero.", "error");
          return;
        }
        try {
          const res = await apiFetch(`/api/torneos/${state.torneoId}/llaves/generar/`, {
            method: "POST",
            body: JSON.stringify({}),
          });
          showToast(
            `Llaves sembradas (${res.clasificados} clasificados — cuadro de ${res.tamano_cuadro}).`,
            "success"
          );
          switchModule("llaves");
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }

    // Botones Llaves / Podio
    const genLlavesBtn = document.getElementById("btn-generar-llaves");
    if (genLlavesBtn) {
      genLlavesBtn.addEventListener("click", async () => {
        if (!state.torneoId) return;
        try {
          const res = await apiFetch(`/api/torneos/${state.torneoId}/llaves/generar/`, {
            method: "POST",
            body: JSON.stringify({}),
          });
          showToast(`Llaves generadas (cuadro de ${res.tamano_cuadro}).`, "success");
          loadLlaves();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }
    const podioTctBtn = document.getElementById("btn-podio-tct");
    if (podioTctBtn) {
      podioTctBtn.addEventListener("click", async () => {
        if (!state.torneoId) return;
        try {
          await apiFetch(`/api/torneos/${state.torneoId}/podio-tct/`, { method: "POST" });
          showToast("Podio fijado desde Todos contra Todos.", "success");
          loadLlaves();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }

    // Mesas
    const relMesasBtn = document.getElementById("btn-reload-mesas");
    if (relMesasBtn) relMesasBtn.addEventListener("click", loadMesas);

    // Caja
    const cuotaBtn = document.getElementById("btn-guardar-cuota");
    if (cuotaBtn) {
      cuotaBtn.addEventListener("click", async () => {
        if (!state.torneoId) return;
        try {
          await apiFetch(`/api/torneos/${state.torneoId}/caja/cuota/`, {
            method: "POST",
            body: JSON.stringify({ cuota_inscripcion: Number(document.getElementById("caja-cuota-input").value) }),
          });
          showToast("Cuota actualizada.", "success");
          loadCaja();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }
    const formMov = document.getElementById("form-caja-mov");
    if (formMov) {
      formMov.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!state.torneoId) return;
        try {
          await apiFetch(`/api/torneos/${state.torneoId}/caja/movimientos/`, {
            method: "POST",
            body: JSON.stringify({
              tipo: document.getElementById("mov-tipo").value,
              concepto: document.getElementById("mov-concepto").value,
              monto: Number(document.getElementById("mov-monto").value),
            }),
          });
          formMov.reset();
          showToast("Movimiento registrado.", "success");
          loadCaja();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }

    // Historial
    const relHistBtn = document.getElementById("btn-reload-historial");
    if (relHistBtn) relHistBtn.addEventListener("click", loadHistorial);
    const cerrHistBtn = document.getElementById("btn-cerrar-hist-det");
    if (cerrHistBtn) cerrHistBtn.addEventListener("click", () => {
      document.getElementById("historial-detalle-card").style.display = "none";
    });

    // ELO
    const eloFiltBtn = document.getElementById("btn-elo-filtrar");
    if (eloFiltBtn) eloFiltBtn.addEventListener("click", loadEloRanking);
    const cerrEloBtn = document.getElementById("btn-cerrar-elo-hist");
    if (cerrEloBtn) cerrEloBtn.addEventListener("click", () => {
      document.getElementById("elo-historial-card").style.display = "none";
    });
    const syncEloBtn = document.getElementById("btn-elo-sync");
    if (syncEloBtn) {
      syncEloBtn.addEventListener("click", async () => {
        if (!state.torneoId) return;
        try {
          const r = await apiFetch(`/api/elo/torneo/${state.torneoId}/sincronizar/`, { method: "POST" });
          showToast(r.mensaje, "success");
          loadEloRanking();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }
    const depEloBtn = document.getElementById("btn-elo-depurar");
    if (depEloBtn) {
      depEloBtn.addEventListener("click", async () => {
        const inst = document.getElementById("elo-filter-inst").value || state.miInstitucion;
        const cat = document.getElementById("elo-filter-cat").value || "";
        try {
          const r = await apiFetch("/api/elo/depurar/", {
            method: "POST",
            body: JSON.stringify({ institucion: inst, categoria: cat }),
          });
          showToast(r.mensaje, "success");
          loadEloRanking();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }

    // Staff, Chat, Online, Import JSON y Reseteo con contraseña
    const formStaff = document.getElementById("form-staff");
    if (formStaff) {
      formStaff.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await apiFetch("/api/admin/staff/", {
            method: "POST",
            body: JSON.stringify({
              username: document.getElementById("st-username").value,
              nombre_completo: document.getElementById("st-nombre").value,
              email: document.getElementById("st-email").value,
              rol: document.getElementById("st-rol").value,
              institucion: document.getElementById("st-inst").value,
              password: document.getElementById("st-pass").value,
              rut: document.getElementById("st-rut").value,
              telefono: document.getElementById("st-tel").value,
              banco: document.getElementById("st-banco").value,
              tipo_cuenta: document.getElementById("st-tipocta").value,
              numero_cuenta: document.getElementById("st-numcta").value,
            }),
          });
          formStaff.reset();
          document.getElementById("st-inst").value = state.miInstitucion;
          showToast("Usuario staff creado.", "success");
          loadStaff();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }

    const formChat = document.getElementById("form-chat");
    if (formChat) {
      formChat.addEventListener("submit", async (e) => {
        e.preventDefault();
        const inp = document.getElementById("chat-input");
        try {
          await apiFetch("/api/admin/chat/", {
            method: "POST",
            body: JSON.stringify({ contenido: inp.value }),
          });
          inp.value = "";
          loadChat();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }
    const cleanChatBtn = document.getElementById("btn-chat-limpiar");
    if (cleanChatBtn) {
      cleanChatBtn.addEventListener("click", async () => {
        if (!confirm("¿Limpiar los mensajes de chat de tu institución?")) return;
        try {
          const r = await apiFetch("/api/admin/chat/limpiar/", {
            method: "POST",
            body: JSON.stringify({ institucion: state.miInstitucion }),
          });
          showToast(r.mensaje, "success");
          loadChat();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }
    const relOnlineBtn = document.getElementById("btn-reload-online");
    if (relOnlineBtn) relOnlineBtn.addEventListener("click", loadOnline);

    const impBtn = document.getElementById("btn-importar-json");
    if (impBtn) {
      impBtn.addEventListener("click", async () => {
        const fileInput = document.getElementById("json-import-file");
        if (!fileInput || !fileInput.files.length) {
          showToast("Selecciona un archivo JSON primero.", "error");
          return;
        }
        try {
          const text = await fileInput.files[0].text();
          const parsed = JSON.parse(text);
          const r = await apiFetch("/api/admin/importar/", {
            method: "POST",
            body: JSON.stringify(parsed),
          });
          showToast(r.mensaje, "success");
          loadTorneos();
        } catch (err) {
          showToast(err.message || "Error al leer JSON.", "error");
        }
      });
    }

    const formReset = document.getElementById("form-reset-sector");
    if (formReset) {
      formReset.addEventListener("submit", async (e) => {
        e.preventDefault();
        const sector = document.getElementById("reset-sector").value;
        const password = document.getElementById("reset-password").value;
        if (!confirm(`¿Confirmas ejecutar el reseteo de '${sector}'? Esta acción no se puede deshacer.`)) return;
        try {
          const r = await apiFetch("/api/admin/resetear/", {
            method: "POST",
            body: JSON.stringify({
              sector,
              password,
              torneo_id: state.torneoId,
              institucion: state.miInstitucion,
            }),
          });
          document.getElementById("reset-password").value = "";
          showToast(r.mensaje, "success");
          cargarModuloActual();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }

    // Guardas para botones de impresión A4 (todos vs grupo seleccionado)
    const btnPrintTodos = document.getElementById("btn-imprimir-a4");
    if (btnPrintTodos) {
      btnPrintTodos.addEventListener("click", (e) => {
        if (!state.torneoId || btnPrintTodos.classList.contains("is-disabled")) {
          e.preventDefault();
          showToast("Selecciona un torneo primero.", "error");
        }
      });
    }
    const btnPrintSel = document.getElementById("btn-imprimir-grupo-sel");
    if (btnPrintSel) {
      btnPrintSel.addEventListener("click", (e) => {
        if (!state.torneoId || state.grupoSeleccionado === null || btnPrintSel.classList.contains("is-disabled")) {
          e.preventDefault();
          showToast("Selecciona un grupo primero para imprimirlo.", "error");
        }
      });
    }

    // Carga inicial
    loadTorneos().then(() => {
      if (state.esArbitro) {
        loadGrupos();
      }
    });
  });
})();
