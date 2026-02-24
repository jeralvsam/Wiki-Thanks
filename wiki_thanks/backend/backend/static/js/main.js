function fetchRevisions() {
    const article = document.getElementById("article").value;

    fetch(`/revisions/?title=${article}`)
        .then(response => response.json())
        .then(data => {
            document.getElementById("output").textContent =
                JSON.stringify(data, null, 2);
        })
        .catch(err => {
            document.getElementById("output").textContent = "Error fetching data";
        });
}
