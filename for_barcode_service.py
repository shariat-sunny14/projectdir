from flask import Flask, request, jsonify
import win32print

app = Flask(__name__)

# Your printer name
PRINTER_NAME = "RP3xx Series 200DPI TSPL (Copy 1)"

# Label width and approximate dot conversion
LABEL_WIDTH_MM = 50
MM_TO_DOTS = 8  # 1 mm ≈ 8 dots (adjust if needed)

def send_tspl_to_printer(item_code, item_name, price):
    """
    Print a compact label:
    1. Barcode at top, centered
    2. Item name below barcode
    3. Price below item name
    """
    # Center X for barcode
    barcode_width = 340  # in dots (adjust for your printer)
    center_x = int((LABEL_WIDTH_MM * MM_TO_DOTS - barcode_width) / 2)

    tspl_cmd = (
        "SIZE 50 mm,25 mm\r\n"   # label size
        "GAP 2 mm,0 mm\r\n"
        "DIRECTION 1\r\n"
        "CLS\r\n"
        # Barcode at top
        f'BARCODE {center_x},10,"128",70,1,0,2,2,"{item_code}"\r\n'
        # Item name below barcode (shifted down further to avoid overlap)
        f'TEXT 10,110,"0",0,1,1,"{item_name}"\r\n'
        # Price below item name (shifted further down)
        f'TEXT 10,140,"0",0,1,1,"Price: {price} Tk"\r\n'
        "PRINT 1,1\r\n"
    )

    try:
        hPrinter = win32print.OpenPrinter(PRINTER_NAME)
        win32print.StartDocPrinter(hPrinter, 1, ("TSPL Barcode", None, "RAW"))
        win32print.StartPagePrinter(hPrinter)
        win32print.WritePrinter(hPrinter, tspl_cmd.encode("ascii"))
        win32print.EndPagePrinter(hPrinter)
        win32print.EndDocPrinter(hPrinter)
        win32print.ClosePrinter(hPrinter)
        return True, "Barcode sent to printer successfully"
    except Exception as e:
        return False, str(e)


@app.route("/print-barcode", methods=["POST"])
def print_barcode():
    try:
        data = request.json

        item_code = data["item_code"]
        item_name = data.get("item_name", "")
        price = data.get("price", "")
        qty = int(data.get("qty", 1))

        for i in range(qty):
            send_tspl_to_printer(item_code, item_name, price)

        return jsonify({
            "status": "success",
            "msg": f"{qty} barcode printed"
        })

    except Exception as e:
        return jsonify({
            "status": "error",
            "msg": str(e)
        }), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=9000)