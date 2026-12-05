async function bootFieldModel() {
    const root = document.getElementById("field-explorer");
    const stage = document.getElementById("field-stage");
    const fallback = document.getElementById("field-fallback");
    const dataElement = document.getElementById("crop-chart-data");
    if (!root || !stage || !dataElement) return;

    let crops;
    try {
        crops = JSON.parse(dataElement.textContent);
    } catch (error) {
        throw new Error("Не удалось прочитать данные культур для 3D-поля", { cause: error });
    }

    const THREE = await import("three");
    const { OrbitControls } = await import("three/addons/controls/OrbitControls.js");

    const format = new Intl.NumberFormat("ru-RU", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
    const valueOrNull = (value) => {
        if (value === null || value === undefined || value === "") return null;
        const parsed = Number(value);
        return Number.isFinite(parsed) ? parsed : null;
    };
    const knownPotential = crops.reduce((sum, crop) => sum + (valueOrNull(crop.potential) ?? 0), 0);

    const width = Math.max(stage.clientWidth, 320);
    const height = Math.max(stage.clientHeight, 320);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#e9e9dc");

    const camera = new THREE.PerspectiveCamera(36, width / height, 0.1, 100);
    const defaultCamera = new THREE.Vector3(10.8, 9.2, 12.5);
    camera.position.copy(defaultCamera);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.7));
    renderer.setSize(width, height);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    renderer.domElement.setAttribute("role", "img");
    renderer.domElement.setAttribute("aria-label", "Интерактивная трёхмерная схема четырёх участков сельскохозяйственных культур");
    stage.insertBefore(renderer.domElement, fallback || null);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.075;
    controls.enablePan = false;
    controls.minDistance = 8.5;
    controls.maxDistance = 22;
    controls.maxPolarAngle = Math.PI * 0.47;
    controls.target.set(0, 0.1, 0);
    controls.update();

    scene.add(new THREE.HemisphereLight(0xfaf8ec, 0x686b55, 2.0));
    const keyLight = new THREE.DirectionalLight(0xfff4dc, 2.5);
    keyLight.position.set(6, 10, 5);
    scene.add(keyLight);
    const fillLight = new THREE.DirectionalLight(0xdce7d4, 1.1);
    fillLight.position.set(-7, 4, -5);
    scene.add(fillLight);

    const materials = {
        soil: new THREE.MeshStandardMaterial({ color: "#887457", roughness: 1 }),
        path: new THREE.MeshStandardMaterial({ color: "#cbbd9e", roughness: 1 }),
        wheat: new THREE.MeshStandardMaterial({ color: "#bd9858", roughness: 0.85 }),
        leaf: new THREE.MeshStandardMaterial({ color: "#71845e", roughness: 0.85, side: THREE.DoubleSide }),
        leafLight: new THREE.MeshStandardMaterial({ color: "#91a06f", roughness: 0.85, side: THREE.DoubleSide }),
        flower: new THREE.MeshStandardMaterial({ color: "#e0b84c", roughness: 0.75 }),
        seed: new THREE.MeshStandardMaterial({ color: "#96764b", roughness: 0.9 }),
        root: new THREE.MeshStandardMaterial({ color: "#c4a982", roughness: 1 }),
        stem: new THREE.MeshStandardMaterial({ color: "#788367", roughness: 0.9 })
    };

    const base = new THREE.Mesh(new THREE.BoxGeometry(9.6, 0.48, 7.0), materials.soil);
    base.position.y = -0.30;
    scene.add(base);

    const pathMaterial = materials.path;
    const pathAcross = new THREE.Mesh(new THREE.BoxGeometry(9.35, 0.025, 0.48), pathMaterial);
    pathAcross.position.set(0, -0.045, 0);
    scene.add(pathAcross);
    const pathDown = new THREE.Mesh(new THREE.BoxGeometry(0.48, 0.025, 6.75), pathMaterial);
    pathDown.position.set(0, -0.043, 0);
    scene.add(pathDown);

    const plotColors = {
        wheat: "#9b8a5e",
        sunflower: "#9a9564",
        soy: "#758568",
        rapeseed: "#9a855e"
    };
    const cropAccent = {
        wheat: 0xb28a50,
        sunflower: 0xd5a846,
        soy: 0x788367,
        rapeseed: 0xa45e45
    };
    const positions = [
        [-2.42, -1.72], [2.42, -1.72],
        [-2.42, 1.72], [2.42, 1.72]
    ];
    const plotGroups = new Map();
    const plotSurfaces = new Map();
    const plotRootParts = new Map();
    const selectionFrames = new Map();
    let rootsVisible = false;
    let selectedCode = null;

    const fieldCropName = document.getElementById("field-crop-name");
    const fieldRegionName = document.getElementById("field-region-name");
    const fieldPotential = document.getElementById("field-potential");
    const fieldRemoved = document.getElementById("field-removed");
    const fieldRetained = document.getElementById("field-retained");
    const fieldShare = document.getElementById("field-share");
    const fieldStatus = document.getElementById("field-status");
    const rootToggle = document.getElementById("field-roots-toggle");
    const resetButton = document.getElementById("field-reset");
    const selectorButtons = Array.from(root.querySelectorAll("[data-field-crop]"));

    if (fieldRegionName) fieldRegionName.textContent = root.dataset.region || "Выбранный регион";

    function createMesh(geometry, material, parent, position, scale = null) {
        const mesh = new THREE.Mesh(geometry, material);
        if (position) mesh.position.set(position[0], position[1], position[2]);
        if (scale) mesh.scale.set(scale[0], scale[1], scale[2]);
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        parent.add(mesh);
        return mesh;
    }

    function addTube(parent, points, radius, material) {
        const curve = new THREE.CatmullRomCurve3(points.map((point) => new THREE.Vector3(...point)));
        return createMesh(new THREE.TubeGeometry(curve, 12, radius, 5, false), material, parent);
    }

    function addLeaf(parent, x, y, z, length, angle, material = materials.leaf) {
        const leaf = createMesh(
            new THREE.SphereGeometry(1, 10, 7), material, parent,
            [x + Math.cos(angle) * length * 0.34, y + Math.sin(angle) * length * 0.34, z],
            [length * 0.5, length * 0.15, 0.035]
        );
        leaf.rotation.z = angle;
        return leaf;
    }

    function addRoots(parent, x, z, codeIndex) {
        const parts = [];
        const main = addTube(parent, [[x, 0.10, z], [x + 0.02, -0.12, z], [x - 0.03, -0.38, z + 0.03], [x, -0.60, z]], 0.016, materials.root);
        parts.push(main);
        for (let i = 0; i < 3; i += 1) {
            const angle = i * Math.PI * 2 / 3 + codeIndex * 0.3;
            const dx = Math.cos(angle);
            const dz = Math.sin(angle);
            parts.push(addTube(parent, [
                [x, -0.02, z],
                [x + dx * 0.18, -0.22, z + dz * 0.16],
                [x + dx * 0.42, -0.48, z + dz * 0.34]
            ], 0.009, materials.root));
        }
        parts.forEach((part) => { part.visible = rootsVisible; });
        return parts;
    }

    function buildPlant(parent, cropCode, x, z, plantIndex, rootParts) {
        const baseY = 0.17;
        const variation = (plantIndex % 3) * 0.07;
        const heights = { wheat: 1.18, sunflower: 1.48, soy: 0.96, rapeseed: 1.12 };
        const height = heights[cropCode] - variation;
        const stemRadius = cropCode === "sunflower" ? 0.055 : 0.035;
        createMesh(
            new THREE.CylinderGeometry(stemRadius * 0.7, stemRadius, height, 7),
            materials.stem, parent,
            [x, baseY + height / 2, z]
        );
        rootParts.push(...addRoots(parent, x, z, plantIndex));

        if (cropCode === "wheat") {
            addLeaf(parent, x, baseY + height * 0.34, z, 0.48, plantIndex % 2 ? -0.65 : 0.65);
            addLeaf(parent, x, baseY + height * 0.62, z, 0.42, plantIndex % 2 ? 0.58 : -0.58, materials.leafLight);
            const earY = baseY + height + 0.09;
            createMesh(new THREE.ConeGeometry(0.09, 0.38, 7), materials.wheat, parent, [x, earY, z]);
            for (let k = 0; k < 4; k += 1) {
                createMesh(new THREE.SphereGeometry(0.045, 7, 6), materials.flower, parent,
                    [x + (k % 2 ? 0.065 : -0.065), earY - 0.12 + k * 0.055, z], [0.85, 1.35, 0.8]);
            }
        } else if (cropCode === "sunflower") {
            addLeaf(parent, x, baseY + height * 0.32, z, 0.66, plantIndex % 2 ? -0.62 : 0.62);
            addLeaf(parent, x, baseY + height * 0.55, z, 0.56, plantIndex % 2 ? 0.58 : -0.58, materials.leafLight);
            const headY = baseY + height + 0.01;
            createMesh(new THREE.SphereGeometry(0.15, 14, 10), materials.seed, parent, [x, headY, z]);
            for (let k = 0; k < 10; k += 1) {
                const angle = k * Math.PI * 2 / 10;
                const petal = createMesh(new THREE.SphereGeometry(0.09, 8, 6), materials.flower, parent,
                    [x + Math.cos(angle) * 0.19, headY + Math.sin(angle) * 0.19, z], [0.65, 1.5, 0.45]);
                petal.rotation.z = angle - Math.PI / 2;
            }
        } else if (cropCode === "soy") {
            addTube(parent, [[x, baseY + 0.35, z], [x + 0.15, baseY + 0.62, z], [x + 0.22, baseY + 0.83, z]], 0.018, materials.stem);
            addLeaf(parent, x, baseY + 0.35, z, 0.38, plantIndex % 2 ? -0.7 : 0.7);
            addLeaf(parent, x + 0.10, baseY + 0.58, z, 0.36, plantIndex % 2 ? 0.7 : -0.7, materials.leafLight);
            for (let k = 0; k < 3; k += 1) {
                const pod = createMesh(new THREE.SphereGeometry(0.08, 8, 6), materials.leafLight, parent,
                    [x + (k - 1) * 0.08, baseY + 0.34 + k * 0.13, z + 0.05], [1.25, 0.48, 0.5]);
                pod.rotation.z = (k - 1) * 0.18;
            }
        } else {
            addTube(parent, [[x, baseY + 0.48, z], [x - 0.18, baseY + 0.78, z], [x - 0.22, baseY + 0.98, z]], 0.018, materials.stem);
            addTube(parent, [[x, baseY + 0.62, z], [x + 0.18, baseY + 0.84, z], [x + 0.23, baseY + 1.02, z]], 0.018, materials.stem);
            addLeaf(parent, x, baseY + 0.38, z, 0.38, plantIndex % 2 ? -0.65 : 0.65);
            for (let k = 0; k < 5; k += 1) {
                const angle = k * 2.4;
                createMesh(new THREE.SphereGeometry(0.055, 8, 6), materials.flower, parent,
                    [x + Math.cos(angle) * 0.25, baseY + 0.98 + (k % 2) * 0.07, z + Math.sin(angle) * 0.20]);
            }
        }
    }

    const plotDescriptors = [
        { code: crops[0]?.code || "wheat", position: positions[0] },
        { code: crops[1]?.code || "sunflower", position: positions[1] },
        { code: crops[2]?.code || "soy", position: positions[2] },
        { code: crops[3]?.code || "rapeseed", position: positions[3] }
    ];

    plotDescriptors.forEach((descriptor, index) => {
        const crop = crops.find((item) => item.code === descriptor.code) || crops[index];
        if (!crop) return;
        const group = new THREE.Group();
        group.position.set(descriptor.position[0], 0, descriptor.position[1]);
        group.userData.cropCode = crop.code;
        scene.add(group);

        const surfaceMaterial = new THREE.MeshStandardMaterial({
            color: plotColors[crop.code] || "#7d8666",
            roughness: 0.95,
            emissive: new THREE.Color(0x000000)
        });
        const surface = createMesh(new THREE.BoxGeometry(3.75, 0.15, 2.55), surfaceMaterial, group, [0, 0.04, 0]);
        surface.userData.cropCode = crop.code;
        plotSurfaces.set(crop.code, surfaceMaterial);

        // Контрастная двойная рамка: тёмная основа + яркая золотистая линия.
        // Она включается только у выбранного участка и не зависит от цвета культуры.
        const selectionFrame = new THREE.Group();
        selectionFrame.position.y = 0.18;
        selectionFrame.visible = false;
        group.add(selectionFrame);

        const frameBase = new THREE.MeshBasicMaterial({ color: 0x26372d, depthWrite: false });
        const frameAccent = new THREE.MeshBasicMaterial({ color: 0xffdf78, depthWrite: false });
        const addFrameBar = (geometry, position, material, renderOrder) => {
            const bar = new THREE.Mesh(geometry, material);
            bar.position.set(position[0], position[1], position[2]);
            bar.renderOrder = renderOrder;
            selectionFrame.add(bar);
        };

        // Наружная тёмная полоса хорошо читается и на светлой, и на зелёной почве.
        addFrameBar(new THREE.BoxGeometry(0.14, 0.08, 2.76), [-1.91, 0, 0], frameBase, 5);
        addFrameBar(new THREE.BoxGeometry(0.14, 0.08, 2.76), [1.91, 0, 0], frameBase, 5);
        addFrameBar(new THREE.BoxGeometry(3.96, 0.08, 0.14), [0, 0, -1.31], frameBase, 5);
        addFrameBar(new THREE.BoxGeometry(3.96, 0.08, 0.14), [0, 0, 1.31], frameBase, 5);

        // Золотистая сердцевина создаёт заметный сигнал выбора без вращения или скачков поля.
        addFrameBar(new THREE.BoxGeometry(0.045, 0.026, 2.62), [-1.91, 0.052, 0], frameAccent, 6);
        addFrameBar(new THREE.BoxGeometry(0.045, 0.026, 2.62), [1.91, 0.052, 0], frameAccent, 6);
        addFrameBar(new THREE.BoxGeometry(3.82, 0.026, 0.045), [0, 0.052, -1.31], frameAccent, 6);
        addFrameBar(new THREE.BoxGeometry(3.82, 0.026, 0.045), [0, 0.052, 1.31], frameAccent, 6);

        const cornerMaterial = new THREE.MeshBasicMaterial({ color: 0xfff0b0, depthWrite: false });
        [[-1.89, -1.29], [-1.89, 1.29], [1.89, -1.29], [1.89, 1.29]].forEach(([cx, cz]) => {
            const marker = new THREE.Mesh(new THREE.SphereGeometry(0.085, 12, 8), cornerMaterial);
            marker.position.set(cx, 0.065, cz);
            marker.renderOrder = 7;
            selectionFrame.add(marker);
        });
        selectionFrames.set(crop.code, selectionFrame);

        const rowLineMaterial = new THREE.MeshStandardMaterial({ color: "#b3a17b", roughness: 1 });
        for (let row = 0; row < 3; row += 1) {
            const line = createMesh(new THREE.BoxGeometry(3.35, 0.018, 0.045), rowLineMaterial, group,
                [0, 0.13, (row - 1) * 0.62]);
            line.userData.cropCode = crop.code;
        }

        const rootParts = [];
        const plantsX = [-1.15, 0, 1.15];
        const plantsZ = [-0.68, 0.68];
        let plantIndex = 0;
        plantsZ.forEach((plantZ) => {
            plantsX.forEach((plantX) => {
                buildPlant(group, crop.code, plantX, plantZ, plantIndex, rootParts);
                plantIndex += 1;
            });
        });
        plotRootParts.set(crop.code, rootParts);
        plotGroups.set(crop.code, group);
    });

    function displayValue(value) {
        const parsed = valueOrNull(value);
        return parsed === null ? "—" : format.format(parsed);
    }

    function chooseCrop(crop, notifyMain = false) {
        if (!crop) return;
        selectedCode = crop.code;
        fieldCropName.textContent = crop.name || "Культура";
        fieldPotential.textContent = displayValue(crop.potential);
        fieldRemoved.textContent = displayValue(crop.removed);
        fieldRetained.textContent = displayValue(crop.retained);
        const share = valueOrNull(crop.potential);
        fieldShare.textContent = share === null || knownPotential <= 0
            ? "—"
            : `${format.format(share / knownPotential * 100)}%`;
        fieldStatus.textContent = crop.status_name || "Показатели выбранного участка";

        selectorButtons.forEach((button) => {
            const active = button.dataset.fieldCrop === crop.code;
            button.classList.toggle("is-active", active);
            button.setAttribute("aria-pressed", String(active));
        });

        plotSurfaces.forEach((material, code) => {
            const active = code === crop.code;
            const baseColor = plotColors[code] || "#7d8666";
            material.color.set(baseColor).multiplyScalar(active ? 1 : 0.76);
            material.emissive.setHex(active ? cropAccent[code] || 0xb28a50 : 0x000000);
            material.emissiveIntensity = active ? 0.24 : 0;
        });
        selectionFrames.forEach((frame, code) => {
            frame.visible = code === crop.code;
        });

        if (notifyMain) {
            window.dispatchEvent(new CustomEvent("agro:crop-request", { detail: { code: crop.code } }));
        }
    }

    selectorButtons.forEach((button) => {
        button.addEventListener("click", () => {
            const crop = crops.find((item) => item.code === button.dataset.fieldCrop);
            chooseCrop(crop, true);
        });
    });

    window.addEventListener("agro:crop-selected", (event) => {
        const crop = crops.find((item) => item.code === event.detail?.code);
        if (crop) chooseCrop(crop, false);
    });

    let rootsShown = false;
    rootToggle?.addEventListener("click", () => {
        rootsShown = !rootsShown;
        plotRootParts.forEach((parts) => parts.forEach((part) => { part.visible = rootsShown; }));
        plotSurfaces.forEach((material) => {
            material.transparent = rootsShown;
            material.opacity = rootsShown ? 0.42 : 1;
            material.depthWrite = !rootsShown;
            material.needsUpdate = true;
        });
        materials.soil.transparent = rootsShown;
        materials.soil.opacity = rootsShown ? 0.38 : 1;
        materials.soil.depthWrite = !rootsShown;
        materials.soil.needsUpdate = true;
        rootToggle.textContent = rootsShown ? "Скрыть корни" : "Показать корни";
    });

    resetButton?.addEventListener("click", () => {
        camera.position.copy(defaultCamera);
        controls.target.set(0, 0.1, 0);
        controls.update();
    });

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let pointerDown = null;

    function cropCodeFromHit(object) {
        let current = object;
        while (current && current !== scene) {
            if (current.userData?.cropCode) return current.userData.cropCode;
            current = current.parent;
        }
        return null;
    }

    function getHit(event) {
        const rect = renderer.domElement.getBoundingClientRect();
        pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
        pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(pointer, camera);
        const hits = raycaster.intersectObjects(Array.from(plotGroups.values()), true);
        return hits.length ? cropCodeFromHit(hits[0].object) : null;
    }

    renderer.domElement.addEventListener("pointerdown", (event) => {
        pointerDown = { x: event.clientX, y: event.clientY };
    });
    renderer.domElement.addEventListener("pointermove", (event) => {
        const code = getHit(event);
        renderer.domElement.style.cursor = code ? "pointer" : "grab";
    });
    renderer.domElement.addEventListener("pointerup", (event) => {
        if (!pointerDown) return;
        const moved = Math.hypot(event.clientX - pointerDown.x, event.clientY - pointerDown.y);
        pointerDown = null;
        if (moved > 5) return;
        const code = getHit(event);
        const crop = crops.find((item) => item.code === code);
        if (crop) chooseCrop(crop, true);
    });

    function resize() {
        const nextWidth = Math.max(stage.clientWidth, 280);
        const nextHeight = Math.max(stage.clientHeight, 300);
        camera.aspect = nextWidth / nextHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(nextWidth, nextHeight);
    }
    if ("ResizeObserver" in window) {
        new ResizeObserver(resize).observe(stage);
    } else {
        window.addEventListener("resize", resize);
    }

    const initialCrop = crops.find((item) => item.code === window.agroCropSelection?.code) || crops[0];
    chooseCrop(initialCrop, false);
    fallback?.classList.add("is-hidden");

    function animate() {
        requestAnimationFrame(animate);
        controls.update();
        renderer.render(scene, camera);
    }
    animate();
}

function showFieldModelError(error) {
    console.error("Не удалось запустить 3D-поле:", error);
    const fallback = document.getElementById("field-fallback");
    if (fallback) {
        fallback.textContent = "3D-поле не загрузилось. Проверь подключение к интернету и обнови страницу.";
        fallback.classList.remove("is-hidden");
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => bootFieldModel().catch(showFieldModelError), { once: true });
} else {
    bootFieldModel().catch(showFieldModelError);
}
