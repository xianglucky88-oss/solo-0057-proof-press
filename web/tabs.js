const tabs = [...document.querySelectorAll('.tab')];
const panels = {
    proof: document.getElementById('tab-proof'),
    batch: document.getElementById('tab-batch'),
};

tabs.forEach(tab => {
    tab.addEventListener('click', () => {
        tabs.forEach(item => item.classList.toggle('active', item === tab));
        Object.entries(panels).forEach(([key, panel]) =>
            panel.classList.toggle('active', key === tab.dataset.tab));
    });
});
