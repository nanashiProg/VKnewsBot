from vkbottle import Keyboard, KeyboardButtonColor, Text

keyboard = (
    Keyboard(one_time=False, inline=False)
    .add(Text("Добавить сообщество/страницу", payload={"command": "set_parsing"}), color=KeyboardButtonColor.POSITIVE)
    .row()
    .add(Text("Button 2"))
    .add(Text("Button 3"))
).get_json()