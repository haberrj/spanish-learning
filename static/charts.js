// Helper functions for charts (optional expansion)

export function createLineChart(elementId, labels, data, labelText, color="blue") {
    return new Chart(document.getElementById(elementId), {
        type: 'line',
        data: {
            labels: labels,
            datasets: [{
                label: labelText,
                data: data,
                borderColor: color,
                fill: false,
                tension: 0.2
            }]
        }
    });
}

export function createBarChart(elementId, labels, data, labelText, color="green") {
    return new Chart(document.getElementById(elementId), {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [{
                label: labelText,
                data: data,
                backgroundColor: color
            }]
        }
    });
}
