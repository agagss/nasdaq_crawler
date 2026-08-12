$(document).ready(function () {

    $("select[name='stock_id']").on("change", function () {

        let stockId = $(this).val();
        let expirationSelect = $("select[name='expiration']");

        // reset dropdown
        expirationSelect.html("<option value=''>-- Select --</option>");

        if (!stockId) return;

        $.ajax({
            url: "/ajax/nasdaq_option",   // <-- your Django URL
            type: "GET",
            data: { stock_id: stockId },
            dataType: "json",

            success: function (data) {
                $.each(data, function (index, item) {
                    expirationSelect.append(
                        $("<option></option>").val(item.id).text(item.text)
                    );
                });
            },

            error: function (jqXHR, textStatus, errorThrown) {
                console.log("AJAX request failed!");
                console.log("textStatus:", textStatus);
                console.log("errorThrown:", errorThrown);
            }
        });

    });

});