/* MLX Studio: wiring and boot. Loaded after the screen files. */
/* ───────────── wiring ───────────── */
function wire() {
  wireEngines();
  wireServerCard();
  wireServerForms();
  wireActivity();
  globalThis.wireFeatures?.();
  $("#testBtn").addEventListener("click", testConnection);
  $("#setDefault").addEventListener("click", setDefaultModel);
  $("#autostartSwitch").addEventListener("change", switchAutostart);
  $("#autostartSwitch").addEventListener("click", (event) => {
    // aria-disabled keeps the focus but not the box: stop it flipping.
    if (event.target.getAttribute("aria-disabled") === "true") event.preventDefault();
  });
  for (const name of THEMES) {
    $(`#theme-${name}`).addEventListener("change", () => chooseTheme(name));
  }
  createPicker("#serverModelSelect", {
    onLeave(escaped) {
      // Leaving the search closes the picker, not the disclosure that holds the
      // button, so what was typed is not lost; Escape goes back to the summary.
      $("#serverAddPicker").hidden = true;
      $("#serverAddBtn").setAttribute("aria-expanded", "false");
      if (escaped) $("#serverAddDetails").querySelector("summary").focus();
    },
  });
  // One click: the disclosure's own line opens the picker and puts the caret in it.
  $("#serverAddDetails").querySelector("summary").addEventListener("click", (event) => {
    event.preventDefault();
    showAddPicker(true);
    $("#serverModelSelectSearch").focus();
    pickers["#serverModelSelect"].open();
  });

  wireModelPill();
  $("#chatModelSelect").addEventListener("change", () => {
    state.chatModel = $("#chatModelSelect").value;
    renderChatMode(state.server);
  });
  for (const key of ["performance_mode", "kv_bits"]) {
    configField(key).addEventListener("change", paintPerformance);
  }
  $("#chatGoServer").addEventListener("click", () => {
    showView("server");
    // The button leaves the screen: keep the focus on something that stays.
    $($("#sidebar").hidden ? '.rail-btn[aria-current="true"]' : ".nav-item.active").focus();
  });

  for (const button of ["#newChatBtn", "#railNewChat"]) {
    $(button).addEventListener("click", () => {
      showView("chat");
      newChat();
    });
  }
  wireChatScreen();
  wireSavedChats();

  $("#sendBtn").addEventListener("click", sendMessage);
  $("#stopBtn").addEventListener("click", async (e) => {
    // Stop takes Send's place: the second click of a double click is not a Stop.
    if (e.detail > 1) return;
    try { await api("/api/chat/stop", { method: "POST", body: "{}" }); } catch (_) {}
  });

  const input = $("#input");
  input.addEventListener("input", () => {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 190) + "px";
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
  });

  $("#searchBtn").addEventListener("click", () => doSearch($("#searchInput").value.trim()));
  $("#searchInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") doSearch($("#searchInput").value.trim());
  });
  $("#showAllBtn").addEventListener("click", () => { $("#searchInput").value = ""; doSearch(""); });

  $("#refreshModelsBtn").addEventListener("click", refreshModels);
  $("#aliasSaveBtn").addEventListener("click", () => saveAlias());
  $("#aliasRemoveBtn").addEventListener("click", () => saveAlias(""));
  $("#aliasCancelBtn").addEventListener("click", closeAlias);
  $("#aliasInput").addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    if (e.key === "Enter") { e.preventDefault(); return saveAlias(); }
    if (e.key === "Escape") { e.preventDefault(); closeAlias(); }
  });
  $("#catalogFilter").addEventListener("change", renderCatalog);

  $("#serverModelSelect").addEventListener("change", addServerModel);
  $("#serverAddBtn").addEventListener("click", () => {
    // The button is its own way in, so the summary must not stand in front of it.
    if ($("#serverAddDetails")) $("#serverAddDetails").open = true;
    showAddPicker(true);
    $("#serverModelSelectSearch").focus();
    pickers["#serverModelSelect"].open();
  });
  createPicker("#configModelSelect");
  createPicker("#ltModelSelect");
  $("#configModelSelect").addEventListener("change",
    (e) => chooseConfigModel(e.target.value));
  $("#configFields").addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.isComposing) return;
    e.preventDefault();
    return saveConfig();
  });
  $("#configSaveBtn").addEventListener("click", saveConfig);
  $("#configResetBtn").addEventListener("click", resetConfig);
  $("#configApplyBtn").addEventListener("click", startFromCard);
  $("#ltModelSelect").addEventListener("change", (e) => {
    setLoadTestModel(e.target.value);
    paintLoadTestControls();
    return loadLoadTest();
  });
  $("#ltSizes").addEventListener("change", (e) => {
    const size = Number(e.target.value);
    if (e.target.checked) state.lt.picked.add(size);
    else state.lt.picked.delete(size);
    ltError("");
    paintLoadTestControls();
  });
  $("#ltAddBtn").addEventListener("click", addCustomSize);
  $("#ltCustom").addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    addCustomSize();
  });
  $("#ltStartBtn").addEventListener("click", startLoadTest);
  $("#ltThinking").addEventListener("change", (e) => { state.lt.thinking = e.target.checked; });
  $("#ltCancelBtn").addEventListener("click", cancelLoadTest);
  $("#ltStopServerBtn").addEventListener("click", stopServer);
  $("#serverBackground").addEventListener("change", () => {
    if (startOnItsWay()) state.keptBox = true;
    state.boxPick[engineId()] = $("#serverBackground").checked;
    serverCardChanged();
  });
  // The first click of a double click moves things: the second would press whatever
  // came under the pointer. Keyboard presses report no click count.
  const secondClick = (e) => {
    if (e.detail > 1 && e.target.closest("button, label")) {
      e.preventDefault();
      e.stopPropagation();
    }
  };
  $("#view-server").addEventListener("click", secondClick, true);
  $("#view-server").addEventListener("mousedown", secondClick, true);

  // One button. While the server runs (and is not starting) it reads Stop and stops
  // it. Otherwise it starts with the card's choices; startFromCard/sendStart already
  // ignore a press while a start is on its way, so an edit made mid-start is kept.
  $("#serverStartBtn").addEventListener("click", () =>
    (state.server?.running && !state.server?.starting) ? stopServer() : startFromCard());
  const dismissNotice = async () => {
    try { await api("/api/server/notice/clear", { method: "POST", body: "{}" }); refreshState(); }
    catch (err) { toast(err.message, true); }
  };
  $("#serverNoticeDismiss").addEventListener("click", dismissNotice);
  $("#serverApplyDismiss").addEventListener("click", () => {
    // The notice goes away with its button: leave the focus on something that stays.
    spareControl().focus();
    return dismissNotice();
  });
  $("#serverRestartBtn").addEventListener("click", async () => {
    // What ran last, not an unapplied choice; the card only when nothing is known.
    let set = usable(state.serverLast);
    if (!set.length) set = serverSet();
    if (!set.length) set = usable([state.snapshot?.server?.repo].filter(Boolean));
    if (!set.length) { toast("No model chosen. Press + Add model, then Start.", true); return; }
    const box = $("#serverBackground").checked;
    const ran = state.serverRan ||
      { engine: state.server?.last_engine || "mlx", anthropic: state.server?.last_anthropic };
    // The box may show another engine's choice: that one is not for this start.
    const background = state.serverLastBackground ??
      (ran.engine === engineId() ? box : backgroundFor(ran.engine));
    const choice = serverChoice(set, ran.engine, ran.anthropic ?? true);
    try {
      await sendStart({ ...choice, background }, "Restarting server…",
        { set: !!state.serverDraft, box: box !== background });
    } catch (err) { toast(err.message, true); }
  });
  $("#copyEndpoint").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText($("#endpointText").textContent); toast("Endpoint copied"); }
    catch (_) { toast("Copy failed", true); }
  });

  $("#refreshLogsBtn").addEventListener("click", loadLogs);
  $("#logFilter").addEventListener("change", loadLogs);
  $("#appLogLevel").addEventListener("change", loadAppLog);
  $("#refreshLogFiles").addEventListener("click", loadLogFiles);
  $("#exportLogsBtn").addEventListener("click", exportDiagnostics);
  $("#copyLogDir").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText($("#logDirPath").textContent);
      toast("Folder path copied");
    } catch (_) { toast("Copy failed", true); }
  });
  $("#clearLogsBtn").addEventListener("click", async () => {
    if (!confirm("Clear the activity log? app.log and launch.log are kept.")) return;
    try { await api("/api/logs/clear", { method: "POST", body: "{}" }); loadLogs(); toast("Log cleared"); }
    catch (err) { toast(err.message, true); }
  });

  $("#checkUpdatesBtn").addEventListener("click", async () => {
    toast("Checking PyPI…");
    try { await api("/api/versions"); refreshState(); toast("Version check complete"); }
    catch (err) { toast(err.message, true); }
  });

  $("#installBtn").addEventListener("click", () => installEngine("mlx"));

  wireDownloadsPage();
  wireImport();
  wireEnginesPage();
  wireToolCards();
}

/* ───────────── boot ───────────── */
(async function boot() {
  wire();
  wireShell();
  showView(location.hash.slice(1) || VIEWS[0]);
  // Without a token every request is refused: say so once and ask for nothing.
  if (!API_TOKEN) return toast("This page has no session. Open MLX Studio from its app icon.", true);
  await refreshState();
  loadCatalog();
  // None runs while a reply streams (a snapshot costs a model-folder scan and
  // competes with the model); refreshState itself keeps one request in flight.
  const poll = async () => {
    if (state.streaming) return;
    await refreshState();
  };
  // The state the sidebar draws is only read while no reply streams; the interval
  // itself stays, so the poll resumes by itself once the reply is over.
  state.pollTimer = setInterval(poll, 4000);
})();
