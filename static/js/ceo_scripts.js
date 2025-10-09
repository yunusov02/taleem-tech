const navbar = document.getElementById("navbar");
const toggle = document.getElementById("navbarToggle");

toggle.addEventListener("click", () => {
    navbar.classList.toggle("open");
});