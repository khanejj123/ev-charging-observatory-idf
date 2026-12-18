/* Leaflet est local ; seuls les fonds routiers demandent une connexion. */
(() => {
  function initialise() {
    const container = document.getElementById('carte-interactive');
    const dataElement = document.getElementById('idf-map-data');
    if (!container || !dataElement || container.dataset.mapReady) return;
    const shell = container.closest('.idf-map-shell');
    const status = shell.querySelector('.idf-map-status');
    if (!window.L) {
      status.textContent = 'La bibliothèque de carte est absente. Rechargez la page ou vérifiez les fichiers statiques.';
      status.hidden = false;
      return;
    }
    const data = JSON.parse(dataElement.textContent);
    const records = data.departements;
    let criterion = data.critere;
    let selected = data.selection;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const map = L.map(container, { minZoom: 2, maxZoom: 20, scrollWheelZoom: false, zoomSnap: 0.25, zoomControl: false,
      zoomAnimation: !reduced, fadeAnimation: !reduced, markerZoomAnimation: !reduced });
    container.idfMap = map;
    const layers = {};
    const labels = L.layerGroup();
    const palette = ['#deebf7', '#9ecae1', '#4292c6', '#2171b5', '#08306b'];
    const indicator = shell.querySelector('.idf-map-indicator');
    const department = shell.querySelector('.idf-map-department');
    const legend = shell.querySelector('.idf-map-legend');
    const details = shell.querySelector('.idf-map-details');
    const demo = shell.querySelector('.idf-map-demo');
    const dashboardForm = document.getElementById('carte-criteria');

    function node(tag, text, className) {
      const element = document.createElement(tag);
      if (text !== undefined) element.textContent = text;
      if (className) element.className = className;
      return element;
    }
    function format(value, field = criterion) {
      if (value === null || value === undefined || !Number.isFinite(value)) return 'Non calculable';
      const decimals = data.criteres[field]?.decimales ?? 0;
      return new Intl.NumberFormat('fr-FR', { maximumFractionDigits: decimals }).format(value);
    }
    function suffix(value, field) {
      return Number.isFinite(value) && data.criteres[field]?.unite === '%' ? ' %' : '';
    }
    function limits() {
      const values = Object.values(records).filter(row => row.actif !== false)
        .map(row => row[criterion]).filter(Number.isFinite);
      return values.length ? [Math.min(...values), Math.max(...values)] : null;
    }
    function colour(value) {
      if (!Number.isFinite(value)) return '#aebbc6';
      const range = limits();
      const index = !range || range[0] === range[1] ? 2 : Math.min(4, Math.floor((value - range[0]) / (range[1] - range[0]) * 5));
      return palette[index];
    }
    // Au niveau des rues, les aplats deviennent presque transparents pour laisser lire le plan.
    const ZOOM_RUES = 12;
    const procheDesRues = () => map.getZoom() >= ZOOM_RUES;
    function style(feature) {
      const code = String(feature.properties.code);
      if (records[code] && records[code].actif === false) {
        return { color: '#9aa9b4', weight: 1, fillColor: '#d6dde3', fillOpacity: 0.05, dashArray: '3 5' };
      }
      const rues = procheDesRues();
      return { color: code === selected ? '#0c4f75' : '#3b6077', weight: code === selected ? 3 : 1.5,
        fillColor: colour(records[code]?.[criterion]),
        fillOpacity: rues ? (code === selected ? 0.12 : 0.06) : (code === selected ? 0.68 : 0.55),
        dashArray: records[code] ? null : '4 4' };
    }
    function showDetails(code) {
      const record = records[code];
      details.replaceChildren();
      if (!record) { details.append(node('p', 'Indicateurs indisponibles pour ce département.')); return; }
      const heading = node('div', undefined, 'idf-map-detail-heading');
      heading.append(node('span', code, 'idf-map-code'), node('strong', record.nom));
      details.append(heading);
      const grid = node('dl', undefined, 'idf-map-stat-grid');
      if (record.actif === false) details.append(node('p', 'Hors de la sélection des filtres avancés.', 'idf-map-inactive'));
      for (const field of data.details) {
        const item = node('div');
        item.append(node('dt', data.criteres[field].label), node('dd', format(record[field], field) + suffix(record[field], field)));
        grid.append(item);
      }
      details.append(grid);
      for (const element of document.querySelectorAll('[data-focus]')) {
        const field = element.dataset.focus;
        element.textContent = field === 'nom' || field === 'departement' ? record[field] :
          format(record[field], field) + suffix(record[field], field);
      }
      for (const row of document.querySelectorAll('tr[data-departement]')) {
        row.classList.toggle('selected-row', row.dataset.departement === code);
      }
      if (dashboardForm) {
        dashboardForm.elements.dep.value = code;
        const url = new URL(window.location.href);
        url.searchParams.set('dep', code);
        window.history.replaceState({}, '', url);
      }
    }
    function popup(code) {
      const record = records[code];
      const content = node('div', undefined, 'idf-map-popup');
      content.append(node('strong', `${code} · ${record?.nom || 'Département'}`));
      if (data.statut.fictif) content.append(node('small', 'Données de démonstration fictives', 'idf-popup-demo'));
      content.append(node('p', `${data.criteres[criterion].label} : ${format(record?.[criterion])} ${Number.isFinite(record?.[criterion]) ? data.criteres[criterion].unite : ''}`));
      if (record?.actif === false) content.append(node('small', 'Hors sélection des filtres', 'idf-popup-demo'));
      const zoom = node('button', 'Zoomer sur ce département');
      zoom.type = 'button';
      zoom.addEventListener('click', () => {
        map.closePopup();
        if (layers[code]?.getBounds) map.fitBounds(layers[code].getBounds(), { padding: [30, 30], maxZoom: 12, animate: !reduced });
        else if (record) map.setView(record.centre, 11, { animate: !reduced });
      });
      content.append(zoom);
      return content;
    }
    function select(code, zoom = false) {
      selected = code;
      department.value = code;
      if (boundaries) boundaries.setStyle(style);
      showDetails(code);
      if (zoom) {
        if (layers[code]?.getBounds) map.fitBounds(layers[code].getBounds(), { padding: [30, 30], maxZoom: 12, animate: !reduced });
        else if (records[code]) map.setView(records[code].centre, 11, { animate: !reduced });
      }
    }
    function updateLegend() {
      const range = limits();
      const meta = data.criteres[criterion];
      legend.replaceChildren(node('strong', `${meta.label} · ${meta.unite}`));
      if (!range) { legend.append(node('span', 'Aucune valeur calculable')); return; }
      const scale = node('div', undefined, 'idf-map-scale');
      for (const colour of palette) {
        const swatch = node('span'); swatch.style.backgroundColor = colour; scale.append(swatch);
      }
      const numbers = node('div', undefined, 'idf-map-scale-values');
      numbers.append(node('span', format(range[0])), node('span', format(range[1])));
      const key = node('div', undefined, 'idf-map-key'); key.append(scale, numbers);
      legend.append(key, node('small', 'Couleurs = valeurs de l’indicateur, sans score de priorité.'));
      if (data.bornes_url) {
        const cle = node('div', undefined, 'idf-map-bornes-key');
        cle.append(node('span', '', 'dot'), node('span', 'Point de charge'), node('span', '', 'dot rapide'), node('span', 'Rapide ≥ 50 kW'), bornesInfo);
        legend.append(cle);
      }
    }

    for (const [key, meta] of Object.entries(data.criteres)) indicator.add(new Option(meta.label, key));
    indicator.value = criterion;
    for (const record of Object.values(records)) department.add(new Option(`${record.departement} · ${record.nom}`, record.departement));
    department.value = selected;
    indicator.addEventListener('change', () => {
      criterion = indicator.value;
      if (boundaries) boundaries.setStyle(style);
      for (const [code, layer] of Object.entries(layers)) layer.setPopupContent(popup(code));
      updateLegend();
      if (dashboardForm) {
        dashboardForm.elements.critere.value = criterion;
        dashboardForm.requestSubmit();
      }
    });
    department.addEventListener('change', () => select(department.value, true));

    // Thèmes du fond de carte, choisis dans la liste « Thème de la carte ». Tous sont gratuits et sans
    // clé API (CARTO en exige une désormais : retiré). Les thèmes « + rues » superposent les noms des
    // rues et routes à une image aérienne. OpenStreetMap exige un Referer, d'où referrerPolicy.
    const osmAttribution = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors';
    const ignAttribution = '&copy; <a href="https://www.ign.fr/" target="_blank" rel="noopener">IGN</a> · Géoplateforme';
    const esriAttribution = 'Tuiles &copy; <a href="https://www.esri.com/" target="_blank" rel="noopener">Esri</a> et contributeurs';
    // updateWhenZooming: false → pas de rafale de tuiles pendant l'animation de zoom (carte plus légère).
    const leger = { maxZoom: 20, keepBuffer: 2, updateWhenZooming: false };
    const ign = (layer, format, natif) => L.tileLayer('https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0'
      + `&LAYER=${layer}&STYLE=normal&TILEMATRIXSET=PM&FORMAT=${format}&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}`, {
      ...leger, maxNativeZoom: natif, attribution: ignAttribution });
    const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services/';
    const esri = (service, natif = 19) => L.tileLayer(`${ESRI}${service}/MapServer/tile/{z}/{y}/{x}`, {
      ...leger, maxNativeZoom: natif, attribution: esriAttribution });
    const osm = (url, natif, mention = '') => L.tileLayer(url, {
      ...leger, maxNativeZoom: natif, referrerPolicy: 'strict-origin-when-cross-origin',
      attribution: osmAttribution + mention });
    const themes = {
      // « Plan » : Plan IGN v2, le fond libre le plus proche du style Google Maps (fond clair, routes blanches/jaunes).
      plan: ['Plan', () => [ign('GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2', 'image/png', 19)]],
      satellite: ['Satellite', () => [esri('World_Imagery'), esri('Reference/World_Transportation'), esri('Reference/World_Boundaries_and_Places')]],
      routier: ['Plan routier (Esri)', () => [esri('World_Street_Map')]],
      osm: ['Rues détaillées (OpenStreetMap)', () => [osm('https://tile.openstreetmap.org/{z}/{x}/{y}.png', 19)]],
      osmfr: ['Rues, style français (OSM France)', () => [osm('https://{s}.tile.openstreetmap.fr/osmfr/{z}/{x}/{y}.png', 19, ' · OSM France')]],
      // Surcouche des rues Esri (blanche) plutôt que TRANSPORTNETWORKS.ROADS de l'IGN, dont les routes
      // rouges se confondaient avec les points de charge.
      aerien: ['Photos aériennes IGN + rues', () => [ign('ORTHOIMAGERY.ORTHOPHOTOS', 'image/jpeg', 19), esri('Reference/World_Transportation'), esri('Reference/World_Boundaries_and_Places')]],
      clair: ['Gris clair (Esri)', () => [esri('Canvas/World_Light_Gray_Base', 16), esri('Canvas/World_Light_Gray_Reference', 16)]],
      sombre: ['Sombre (Esri)', () => [esri('Canvas/World_Dark_Gray_Base', 16), esri('Canvas/World_Dark_Gray_Reference', 16)]],
      topo: ['Relief (OpenTopoMap)', () => [osm('https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', 17, ' · SRTM · &copy; OpenTopoMap (CC-BY-SA)')]],
      velo: ['Pistes cyclables (CyclOSM)', () => [osm('https://{s}.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png', 19, ' · CyclOSM')]],
    };
    const themeSelect = shell.querySelector('.idf-map-theme');
    const CLE_THEME = 'idf-map-theme-v2';
    let fond = null;
    let themeCourant = 'plan';
    let dernierPlan = 'plan';
    let loadedTiles = 0;
    let errors = 0;
    const majBascule = [];
    function appliquerTheme(cle, memoriser = false) {
      if (!themes[cle]) cle = 'plan';
      themeCourant = cle;
      if (cle !== 'satellite') dernierPlan = cle;
      if (fond) map.removeLayer(fond);
      loadedTiles = 0; errors = 0; status.hidden = true;
      const couches = themes[cle][1]().map((layer, i) => {
        layer.setZIndex(i + 1);
        layer.on('tileload', () => { loadedTiles++; errors = 0; status.hidden = true; });
        layer.on('tileerror', () => {
          errors++;
          if (loadedTiles || errors < 4) return;
          status.textContent = `Le thème « ${themes[cle][0]} » ne charge pas (connexion Internet ou serveur indisponible). Choisissez un autre thème. Les contours et les indicateurs restent consultables.`;
          status.hidden = false;
        });
        return layer;
      });
      fond = L.layerGroup(couches).addTo(map);
      if (themeSelect) themeSelect.value = cle;
      for (const maj of majBascule) maj();
      if (memoriser) try { localStorage.setItem(CLE_THEME, cle); } catch (_) { /* stockage indisponible : sans effet */ }
    }
    if (themeSelect) {
      for (const [cle, [label]] of Object.entries(themes)) themeSelect.add(new Option(label, cle));
      themeSelect.addEventListener('change', () => appliquerTheme(themeSelect.value, true));
    }
    let themeInitial = 'plan';
    try { themeInitial = localStorage.getItem(CLE_THEME) || 'plan'; } catch (_) { /* défaut */ }
    appliquerTheme(themeInitial);
    const boundaries = data.geojson ? L.geoJSON(data.geojson, {
      style,
      onEachFeature(feature, layer) {
        const code = String(feature.properties.code);
        layers[code] = layer;
        layer.bindTooltip(node('span', `${code} · ${records[code]?.nom || feature.properties.nom || ''}`), { sticky: true });
        layer.bindPopup(popup(code));
        layer.on('click', () => select(code));
        layer.on('mouseover', () => layer.setStyle({ weight: 3, fillOpacity: procheDesRues() ? 0.15 : 0.72 }));
        layer.on('mouseout', () => layer.setStyle(style(feature)));
      }
    }).addTo(map) : null;
    for (const record of Object.values(records)) {
      const code = record.departement;
      const label = node('span', code, 'idf-department-badge');
      const marker = L.marker(record.centre, { icon: L.divIcon({ html: label, className: 'idf-department-label', iconSize: [32, 24], iconAnchor: [16, 12] }),
        title: record.nom, alt: `${code} · ${record.nom}` }).addTo(labels);
      marker.bindTooltip(node('span', `${record.nom} (${code})`));
      marker.bindPopup(popup(code));
      marker.on('click', () => select(code));
      if (!boundaries) layers[code] = marker;
    }
    labels.addTo(map);

    // Points rouges : un point par point de charge public localisé (fichier produit par le notebook 01).
    // Un seul canvas dessine uniquement les points visibles, au lieu de 20 000 objets Leaflet :
    // la carte reste fluide au zoom et au déplacement. Le clic est géré par une recherche du point le plus proche.
    map.createPane('bornes'); map.getPane('bornes').style.zIndex = 450;
    map.getPane('bornes').style.pointerEvents = 'none';
    const bornesInfo = node('span', '', 'idf-map-bornes-count');
    const fmt = new Intl.NumberFormat('fr-FR');
    // Points plus gros au niveau des rues pour rester cliquables.
    const echelleBornes = () => (map.getZoom() >= 16 ? 2.2 : map.getZoom() >= 14 ? 1.6 : 1);
    const estRapide = kw => Number.isFinite(kw) && kw >= 50;
    const pastilles = new Map();
    function stylesBornes(k) { // pastilles pré-dessinées, en cache par niveau d'agrandissement
      if (!pastilles.has(k)) pastilles.set(k, [pastille(2.6 * k, '#ef4444', '#b91c1c', 0.6), pastille(4 * k, '#b91c1c', '#450a0a', 1)]);
      return pastilles.get(k);
    }
    function pastille(rayon, remplissage, contour, trait) {
      const dpr = window.devicePixelRatio || 1;
      const demi = rayon + trait + 1;
      const c = document.createElement('canvas');
      c.width = c.height = Math.ceil(demi * 2 * dpr);
      const g = c.getContext('2d');
      g.scale(dpr, dpr);
      g.beginPath(); g.arc(demi, demi, rayon, 0, Math.PI * 2);
      g.globalAlpha = 0.95; g.fillStyle = remplissage; g.fill();
      g.globalAlpha = 1; g.lineWidth = trait; g.strokeStyle = contour; g.stroke();
      return { c, demi };
    }
    const BornesLayer = L.Layer.extend({
      setPoints(points) {
        const n = points.length;
        this._pts = points;
        this._x = new Float64Array(n); this._y = new Float64Array(n);
        this._rapide = new Uint8Array(n); this._actif = new Uint8Array(n);
        points.forEach(([lat, lon, dep, kw], i) => {
          const p = map.project([lat, lon], 0);
          this._x[i] = p.x; this._y[i] = p.y;
          this._rapide[i] = estRapide(kw) ? 1 : 0;
          this._actif[i] = records[dep] && records[dep].actif === false ? 0 : 1;
        });
        this.nombre = this._actif.reduce((s, v) => s + v, 0);
        if (this._map) this._redessiner();
        return this;
      },
      onAdd(m) {
        this._canvas = L.DomUtil.create('canvas', 'idf-bornes-canvas leaflet-zoom-animated', m.getPane('bornes'));
        // « moveend » suit toujours un zoom ou un déplacement : un seul dessin par changement de vue.
        m.on('moveend resize', this._redessiner, this);
        if (m.options.zoomAnimation && L.Browser.any3d) m.on('zoomanim', this._animer, this);
        this._redessiner();
      },
      onRemove(m) {
        L.DomUtil.remove(this._canvas);
        m.off('moveend resize', this._redessiner, this);
        m.off('zoomanim', this._animer, this);
      },
      _animer(e) { // même technique que L.ImageOverlay : le canvas suit l'animation de zoom sans redessin
        if (!this._bounds) return;
        const offset = this._map._latLngBoundsToNewLayerBounds(this._bounds, e.zoom, e.center).min;
        L.DomUtil.setTransform(this._canvas, offset, this._map.getZoomScale(e.zoom));
      },
      _ecran() {
        return { s: this._map.getZoomScale(this._map.getZoom(), 0), o: this._map.getPixelBounds().min };
      },
      _redessiner() {
        const m = this._map;
        if (!m || !this._x) return;
        const taille = m.getSize(), dpr = window.devicePixelRatio || 1, cv = this._canvas;
        const w = Math.round(taille.x * dpr), h = Math.round(taille.y * dpr);
        if (cv.width !== w || cv.height !== h) { // réallouer le canvas seulement si la taille change
          cv.width = w; cv.height = h;
          cv.style.width = `${taille.x}px`; cv.style.height = `${taille.y}px`;
        }
        L.DomUtil.setPosition(cv, m.containerPointToLayerPoint([0, 0]));
        this._bounds = m.getBounds();
        const g = cv.getContext('2d');
        g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, w, h);
        g.setTransform(dpr, 0, 0, dpr, 0, 0);
        const styles = stylesBornes(echelleBornes());
        const { s, o } = this._ecran();
        // Un seul dessin par pixel : en vue régionale, des centaines de points se superposent exactement.
        const pris = new Uint8Array((taille.x + 1) * (taille.y + 1));
        const aDessiner = [[], []];
        for (const rapide of [1, 0]) { // sélection : les bornes rapides prioritaires sur un pixel partagé
          const marge = styles[rapide].demi;
          for (let i = 0; i < this._x.length; i++) {
            if (!this._actif[i] || this._rapide[i] !== rapide) continue;
            const x = this._x[i] * s - o.x, y = this._y[i] * s - o.y;
            if (x < 0 || y < 0 || x > taille.x || y > taille.y) {
              if (x < -marge || y < -marge || x > taille.x + marge || y > taille.y + marge) continue;
            } else {
              const cle = (y | 0) * (taille.x + 1) + (x | 0);
              if (pris[cle]) continue;
              pris[cle] = 1;
            }
            aDessiner[rapide].push(x, y);
          }
        }
        for (const rapide of [0, 1]) { // dessin : les bornes rapides par-dessus
          const { c, demi } = styles[rapide], cote = demi * 2, xy = aDessiner[rapide];
          for (let j = 0; j < xy.length; j += 2) g.drawImage(c, xy[j] - demi, xy[j + 1] - demi, cote, cote);
        }
      },
      trouver(point) { // indice du point le plus proche du pixel cliqué, ou -1
        if (!this._map || !this._x) return -1;
        const { s, o } = this._ecran();
        let meilleur = -1, d2 = (4 * echelleBornes() + 4) ** 2;
        for (let i = 0; i < this._x.length; i++) {
          if (!this._actif[i]) continue;
          const dx = this._x[i] * s - o.x - point.x, dy = this._y[i] * s - o.y - point.y;
          const d = dx * dx + dy * dy;
          if (d < d2) { d2 = d; meilleur = i; }
        }
        return meilleur;
      },
      autour(lat, lon, rayon) { // points actifs à moins de « rayon » mètres
        let n = 0, rapides = 0, min = Infinity;
        const kx = 111320 * Math.cos(lat * Math.PI / 180);
        (this._pts || []).forEach(([la, lo], i) => {
          if (!this._actif[i]) return;
          const d = Math.hypot((la - lat) * 110574, (lo - lon) * kx);
          if (d <= rayon) { n++; rapides += this._rapide[i]; }
          if (d < min) min = d;
        });
        return { n, rapides, min };
      },
    });
    const bornesLayer = new BornesLayer();
    function popupBorne(i) {
      const [lat, lon, dep, kw] = bornesLayer._pts[i];
      const rapide = estRapide(kw);
      const box = node('div', undefined, 'idf-map-popup');
      box.append(node('strong', `Point de charge public · ${dep} ${records[dep]?.nom || ''}`),
        node('p', Number.isFinite(kw) ? `Puissance nominale : ${fmt.format(kw)} kW${rapide ? ' (recharge rapide)' : ''}` : 'Puissance non renseignée'));
      if (data.statut.fictif) box.append(node('small', 'Position fictive (démonstration)', 'idf-popup-demo'));
      const itineraire = node('a', 'Itinéraire ↗', 'idf-popup-link');
      itineraire.href = `https://www.google.com/maps/dir/?api=1&destination=${lat},${lon}`;
      itineraire.target = '_blank'; itineraire.rel = 'noopener';
      box.append(itineraire);
      L.popup({ offset: [0, -3] }).setLatLng([lat, lon]).setContent(box).openOn(map);
    }
    // Le clic sur un point passe avant le clic sur le département situé dessous.
    let appui = null;
    container.addEventListener('pointerdown', e => { appui = [e.clientX, e.clientY]; }, true);
    container.addEventListener('click', e => {
      if (!map.hasLayer(bornesLayer) || e.target.closest('.leaflet-control, .leaflet-popup, .leaflet-marker-icon')) return;
      if (appui && Math.hypot(e.clientX - appui[0], e.clientY - appui[1]) > 5) return;
      const i = bornesLayer.trouver(map.mouseEventToContainerPoint(e));
      if (i < 0) return;
      e.stopPropagation(); e.preventDefault();
      popupBorne(i);
    }, true);
    if (data.bornes_url && window.fetch) {
      fetch(data.bornes_url).then(r => (r.ok ? r.json() : Promise.reject(r.status))).then(json => {
        bornesLayer.setPoints(json.points || []).addTo(map);
        bornesInfo.textContent = `${fmt.format(bornesLayer.nombre)} points de charge affichés`;
      }).catch(() => { bornesInfo.textContent = 'Points de charge indisponibles (relancer le notebook 01).'; });
    }
    const regionBounds = boundaries ? boundaries.getBounds() : L.latLngBounds(Object.values(records).map(row => row.centre));
    function resetView() {
      map.closePopup();
      if (regionBounds.isValid()) map.fitBounds(regionBounds, { padding: [24, 24], animate: false });
      else map.setView([48.8566, 2.3522], 8);
    }
    resetView();
    // Filtre actif : on cadre directement sur les départements sélectionnés.
    const actifs = Object.keys(layers).filter(code => records[code] && records[code].actif !== false);
    if (actifs.length && actifs.length < Object.keys(layers).length) {
      const cadre = L.latLngBounds([]);
      for (const code of actifs) if (layers[code].getBounds) cadre.extend(layers[code].getBounds());
      if (cadre.isValid()) map.fitBounds(cadre, { padding: [24, 24], animate: false });
    }
    let modeRues = procheDesRues();
    map.on('zoomend', () => {
      if (map.getZoom() > 11) map.removeLayer(labels);
      else if (showData.checked) labels.addTo(map);
      if (procheDesRues() !== modeRues) {
        modeRues = procheDesRues();
        if (boundaries) boundaries.setStyle(style);
      }
    });

    // ---- Commandes façon Google Maps : recherche, Plan/Satellite, Ma position, zoom en bas à droite ----
    // (dans les coins du bas, le dernier contrôle ajouté se place au-dessus des autres)
    L.control.scale({ imperial: false, position: 'bottomright' }).addTo(map);
    L.control.zoom({ position: 'bottomright', zoomInTitle: 'Zoom avant', zoomOutTitle: 'Zoom arrière' }).addTo(map);
    const repere = L.divIcon({ className: 'idf-pin', iconSize: [28, 40], iconAnchor: [14, 40], popupAnchor: [0, -36],
      html: '<svg viewBox="0 0 28 40" width="28" height="40" aria-hidden="true"><path d="M14 1C7 1 1.5 6.5 1.5 13.4 1.5 23 14 39 14 39s12.5-16 12.5-25.6C26.5 6.5 21 1 14 1z" fill="#1a73e8" stroke="#fff" stroke-width="2"/><circle cx="14" cy="13.5" r="5" fill="#fff"/></svg>' });
    let epingle = null;
    function placerRepere(lat, lon, titre, zoom = 16) {
      map.setView([lat, lon], Math.max(map.getZoom(), zoom));
      if (epingle) map.removeLayer(epingle);
      const box = node('div', undefined, 'idf-map-popup');
      box.append(node('strong', titre));
      if (bornesLayer._pts) {
        const { n, rapides, min } = bornesLayer.autour(lat, lon, 500);
        box.append(node('p', n ? `${fmt.format(n)} point${n > 1 ? 's' : ''} de charge public${n > 1 ? 's' : ''} à moins de 500 m`
          + (rapides ? ` (dont ${fmt.format(rapides)} rapide${rapides > 1 ? 's' : ''})` : '') : 'Aucun point de charge public à moins de 500 m.'));
        if (Number.isFinite(min)) box.append(node('small', `Le plus proche : ${min < 1000 ? `${fmt.format(Math.round(min / 10) * 10)} m` : `${fmt.format(Math.round(min / 100) / 10)} km`}`));
      }
      epingle = L.marker([lat, lon], { icon: repere, title: titre, zIndexOffset: 1000 }).addTo(map).bindPopup(box).openPopup();
    }

    const recherche = L.control({ position: 'topleft' });
    recherche.onAdd = () => {
      const box = node('div', undefined, 'idf-search');
      const input = node('input');
      input.type = 'search'; input.placeholder = 'Rechercher une adresse, une ville, un lieu…';
      input.autocomplete = 'off'; input.setAttribute('aria-label', 'Rechercher une adresse sur la carte');
      const liste = node('ul', undefined, 'idf-search-results');
      liste.hidden = true; liste.setAttribute('role', 'listbox');
      box.append(node('span', '⌕', 'idf-search-icon'), input, liste);
      let minuteur = null, requete = null, resultats = [], actif = -1;
      const fermer = () => { liste.hidden = true; actif = -1; };
      const choisir = r => { input.value = r.fulltext; fermer(); placerRepere(r.y, r.x, r.fulltext); };
      function afficher(message) {
        liste.replaceChildren();
        if (message) liste.append(node('li', message, 'idf-search-empty'));
        resultats.forEach((r, i) => {
          const li = node('li'); li.setAttribute('role', 'option'); li.setAttribute('aria-selected', String(i === actif));
          const [nom, ...reste] = r.fulltext.split(', ');
          li.append(node('span', '📍', 'idf-search-pin'), node('span', nom), node('small', reste.join(', ')));
          li.addEventListener('mousedown', ev => { ev.preventDefault(); choisir(r); });
          liste.append(li);
        });
        liste.hidden = !message && !resultats.length;
      }
      async function chercher(q) {
        requete?.abort(); requete = new AbortController();
        const c = map.getCenter();
        try {
          const r = await fetch(`https://data.geopf.fr/geocodage/completion?text=${encodeURIComponent(q)}&maximumResponses=6&lonlat=${c.lng.toFixed(4)},${c.lat.toFixed(4)}`, { signal: requete.signal });
          resultats = (await r.json()).results || []; actif = -1;
          afficher(resultats.length ? '' : 'Aucun résultat');
        } catch (err) {
          if (err.name !== 'AbortError') { resultats = []; afficher('Recherche indisponible (connexion Internet requise).'); }
        }
      }
      input.addEventListener('input', () => {
        clearTimeout(minuteur);
        const q = input.value.trim();
        if (q.length < 3) { resultats = []; fermer(); return; }
        minuteur = setTimeout(() => chercher(q), 220);
      });
      input.addEventListener('keydown', ev => {
        if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
          if (!resultats.length) return;
          ev.preventDefault();
          actif = (actif + (ev.key === 'ArrowDown' ? 1 : -1) + resultats.length) % resultats.length;
          afficher();
        } else if (ev.key === 'Enter') {
          ev.preventDefault();
          if (resultats.length) choisir(resultats[Math.max(actif, 0)]);
        } else if (ev.key === 'Escape') fermer();
      });
      input.addEventListener('blur', () => setTimeout(fermer, 150));
      input.addEventListener('focus', () => { if (resultats.length) afficher(); });
      L.DomEvent.disableClickPropagation(box); L.DomEvent.disableScrollPropagation(box);
      return box;
    };
    recherche.addTo(map);

    const position = L.control({ position: 'bottomright' });
    position.onAdd = () => {
      const bar = node('div', undefined, 'leaflet-bar idf-locate');
      const bouton = node('a', '◎'); bouton.href = '#'; bouton.role = 'button';
      bouton.title = 'Ma position'; bouton.setAttribute('aria-label', 'Afficher ma position');
      bouton.addEventListener('click', ev => {
        ev.preventDefault();
        bouton.classList.add('idf-locating');
        map.locate({ enableHighAccuracy: true, timeout: 10000 });
      });
      map.on('locationfound', ev => { bouton.classList.remove('idf-locating'); placerRepere(ev.latlng.lat, ev.latlng.lng, 'Votre position'); });
      map.on('locationerror', () => {
        bouton.classList.remove('idf-locating');
        status.textContent = 'Position indisponible : autorisez la localisation dans le navigateur.';
        status.hidden = false; setTimeout(() => { status.hidden = true; }, 5000);
      });
      bar.append(bouton);
      L.DomEvent.disableClickPropagation(bar);
      return bar;
    };
    position.addTo(map);

    // Vignette Plan / Satellite en bas à gauche, comme Google Maps : elle montre le fond qu'on obtiendra.
    const bascule = L.control({ position: 'bottomleft' });
    bascule.onAdd = () => {
      const bouton = node('button', undefined, 'idf-basemap-toggle');
      bouton.type = 'button';
      const vignette = node('span', undefined, 'idf-basemap-thumb');
      const texte = node('span', '', 'idf-basemap-label');
      bouton.append(vignette, texte);
      const maj = () => {
        const versSatellite = themeCourant !== 'satellite';
        texte.textContent = versSatellite ? 'Satellite' : 'Plan';
        bouton.title = versSatellite ? 'Afficher la vue satellite' : 'Afficher le plan';
        const z = 12, c = map.getCenter();
        const x = Math.floor((c.lng + 180) / 360 * 2 ** z);
        const r = c.lat * Math.PI / 180;
        const y = Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * 2 ** z);
        vignette.style.backgroundImage = versSatellite
          ? `url("${ESRI}World_Imagery/MapServer/tile/${z}/${y}/${x}")`
          : `url("https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&STYLE=normal&TILEMATRIXSET=PM&FORMAT=image/png&TILEMATRIX=${z}&TILEROW=${y}&TILECOL=${x}")`;
      };
      majBascule.push(maj);
      map.on('moveend', maj);
      bouton.addEventListener('click', () => appliquerTheme(themeCourant === 'satellite' ? dernierPlan : 'satellite', true));
      L.DomEvent.disableClickPropagation(bouton);
      maj();
      return bouton;
    };
    bascule.addTo(map);
    const options = L.control({ position: 'topright' });
    let showData;
    options.onAdd = () => {
      const box = node('div', undefined, 'idf-map-layer-control');
      const label = node('label');
      showData = node('input'); showData.type = 'checkbox'; showData.checked = true;
      label.append(showData, node('span', 'Données par département'));
      showData.addEventListener('change', () => {
        if (boundaries) { if (showData.checked) boundaries.addTo(map); else map.removeLayer(boundaries); }
        if (showData.checked && map.getZoom() <= 11) labels.addTo(map); else map.removeLayer(labels);
      });
      box.append(label);
      if (data.bornes_url) {
        const labelBornes = node('label');
        const showBornes = node('input'); showBornes.type = 'checkbox'; showBornes.checked = true;
        labelBornes.append(showBornes, node('span', 'Points de charge (rouge)'));
        showBornes.addEventListener('change', () => { if (showBornes.checked) bornesLayer.addTo(map); else map.removeLayer(bornesLayer); });
        box.append(labelBornes);
      }
      const google = node('a', 'Ouvrir dans Google Maps ↗');
      google.target = '_blank'; google.rel = 'noopener';
      const updateGoogleLink = () => { const centre = map.getCenter(); google.href = `https://www.google.com/maps/@${centre.lat},${centre.lng},${Math.round(map.getZoom())}z`; };
      map.on('moveend', updateGoogleLink); updateGoogleLink(); box.append(google);
      L.DomEvent.disableClickPropagation(box); L.DomEvent.disableScrollPropagation(box);
      return box;
    };
    options.addTo(map);
    // Molette comme Google Maps intégré : Ctrl + molette (ou pincement du pavé tactile) zoome ; la molette
    // seule fait défiler la page et affiche un rappel. Après un clic sur la carte, la molette seule zoome aussi.
    map.on('click', () => map.scrollWheelZoom.enable());
    container.addEventListener('mouseleave', () => map.scrollWheelZoom.disable());
    const rappel = node('div', 'Utilisez Ctrl + molette pour zoomer sur la carte', 'idf-map-wheel-hint');
    container.append(rappel);
    let cumul = 0, zoomMinuteur = null, rappelMinuteur = null;
    container.addEventListener('wheel', ev => {
      if (map.scrollWheelZoom.enabled() || ev.target.closest('.leaflet-control')) return;
      if (!ev.ctrlKey && !ev.metaKey) {
        rappel.classList.add('visible');
        clearTimeout(rappelMinuteur);
        rappelMinuteur = setTimeout(() => rappel.classList.remove('visible'), 1100);
        return;
      }
      ev.preventDefault();
      rappel.classList.remove('visible');
      cumul += ev.deltaMode === 1 ? ev.deltaY * 40 : ev.deltaY;
      const point = map.mouseEventToContainerPoint(ev);
      clearTimeout(zoomMinuteur);
      zoomMinuteur = setTimeout(() => {
        const pas = Math.max(-2, Math.min(2, -cumul / 120));
        cumul = 0;
        map.setZoomAround(point, map.getZoom() + pas);
      }, 35);
    }, { passive: false });
    shell.querySelector('.idf-map-reset').addEventListener('click', resetView);
    const fullscreen = shell.querySelector('.idf-map-fullscreen');
    fullscreen.addEventListener('click', async () => {
      if (document.fullscreenElement) await document.exitFullscreen();
      else if (shell.classList.contains('idf-map-expanded')) shell.classList.remove('idf-map-expanded');
      else {
        try { await shell.requestFullscreen(); }
        catch (_) { shell.classList.add('idf-map-expanded'); }
      }
      fullscreen.textContent = document.fullscreenElement || shell.classList.contains('idf-map-expanded') ? '⛶ Réduire' : '⛶ Agrandir';
      map.invalidateSize();
    });
    document.addEventListener('fullscreenchange', () => {
      fullscreen.textContent = document.fullscreenElement ? '⛶ Réduire' : '⛶ Agrandir'; map.invalidateSize();
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape') { shell.classList.remove('idf-map-expanded'); fullscreen.textContent = '⛶ Agrandir'; map.invalidateSize(); }
    });
    if (window.ResizeObserver) new ResizeObserver(() => map.invalidateSize()).observe(container);
    demo.textContent = data.statut.fictif ? 'DÉMONSTRATION · Indicateurs fictifs, géographie réelle.' : 'Indicateurs issus des fichiers officiels traités.';
    demo.classList.toggle('idf-map-official', !data.statut.fictif);
    const source = shell.querySelector('.idf-map-source');
    const sourceLink = node('a', data.geojson?.source?.nom || 'Contours départementaux indisponibles : repères approximatifs, pas des bornes individuelles.');
    sourceLink.href = 'https://www.data.gouv.fr/datasets/contours-administratifs';
    sourceLink.target = '_blank'; sourceLink.rel = 'noopener';
    source.append(sourceLink, node('span', `Parc VP : ${data.statut.annee_recente || 'millésime non renseigné'} · Sources des indicateurs : IRVE / SDES`));
    updateLegend();
    if (selected) showDetails(selected);
    container.dataset.mapReady = 'true';
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialise);
  else initialise();
})();
