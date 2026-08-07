import aiohttp
from vkbottle.bot import Bot, Message
from vkbottle import PhotoMessageUploader
from vkbottle import BaseStateGroup
import requests
import os
import json
import csv
import time
from auth_data import bot_token, parse_token
from keyboards import keyboard

vk_parse_token = parse_token

bot = Bot(token=bot_token)

# Создаем загрузчик фотографий для сообщений
photo_uploader = PhotoMessageUploader(bot.api)

@bot.on.message(text="Начать")
async def hi_handler(message: Message):

    await message.answer(f"Приветствую! Это бот, который может собирать новости из нужных вам источников!", keyboard=keyboard)

@bot.on.message(text="Привет")
async def hi_handler(message: Message):
    user_id = message.from_id
    await message.answer(f"Ваш ID: {user_id}")

# Задача, которая будет выполняться каждые 2 минуты
@bot.loop_wrapper.interval(minutes=1)
async def send_periodic_message():
    vk_groups_list = []
    with open(f"vk_groups/vk_groups.csv", mode="r", newline="", encoding="utf-8") as file:
        reader = csv.reader(file)

        for row in reader:
            # row — это список, например: ['Купить молоко']
            # Проверяем, что строка не пустая, и берем первый элемент [0]
            if row:
                vk_groups_list.append(row[0])
    print(vk_groups_list)
    for id in vk_groups_list:
        print(id)
        count = 4

        url = f"https://api.vk.com/method/wall.get?domain={id}&count={count}&access_token={vk_parse_token}&v=5.199"
        req = requests.get(url)
        src = req.json()

        # проверяем существует ли директория с именем группы
        if os.path.exists(f"vk_groups/{id}"):
            print(f"Директория с именем {id} уже существует!")
        else:
            os.mkdir(f"vk_groups/{id}")
        # Сохраняем данные в json файл, чтобы видеть структуру
        with open(f"vk_groups/{id}/{id}.json", "w", encoding="utf-8") as file:
            json.dump(src, file, indent=4, ensure_ascii=False)

        # собираем ID новых постов в список
        fresh_posts_id = []
        posts = src["response"]["items"]

        # собираем последние N постов из группы в список fresh_posts_id
        for fresh_post_id in posts:
            fresh_post_id = fresh_post_id["id"]
            fresh_posts_id.append(fresh_post_id)
        print(fresh_posts_id)
        '''Проверка, если файла не существует, значит это первый
            парсинг группы(отправляем все новые посты). Иначе начинаем
            проверку и отправляем только новые посты.'''

        if not os.path.exists(f"vk_groups/{id}/exists_posts_{id}.csv"):
            print("Файла с ID постов не существует, создаем файл!")

            with open(f"vk_groups/{id}/exists_posts_{id}.csv", mode="w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                # Заголовки колонок (столбцов)
                writer.writerow(["ID"])

        vk_posts_list = []

        with open(f"vk_groups/{id}/exists_posts_{id}.csv", mode="r", newline="", encoding="utf-8") as file:
            reader = csv.reader(file)
            next(reader)  # Пропускаем строку-заголовок ("ID")

            for row in reader:
                # row — это список, например: ['Купить молоко']
                # Проверяем, что строка не пустая, и берем первый элемент [0]
                if row:
                    vk_posts_list.append(int(row[0]))
        print(vk_posts_list)
        # проверяем новые посты на наличие в уже паршенных постах, и если пост уже есть, то удаляем его из
        # списка свежих постов
        new_fresh_posts_id = fresh_posts_id.copy()
        for i in fresh_posts_id:
            # print(i)
            if i in vk_posts_list:
                print(f"такой пост уже есть, {i} удаляем из списка {fresh_posts_id}")
                new_fresh_posts_id.remove(i)
            else:
                print(f"новый пост {i}, добавляем его в таблицу с постами")
                with open(f"vk_groups/{id}/exists_posts_{id}.csv", mode="a", newline="", encoding="utf-8") as file:
                    writer = csv.writer(file)
                    # ВАЖНО: оборачиваем переменную в квадратные скобки [ ],
                    # чтобы Python понял, что это одна ячейка, а не буквы слова
                    writer.writerow([i])

        print(f"Итоговый вид списка свежих постов:{new_fresh_posts_id}")

        new_posts = []
        if len(new_fresh_posts_id) != 0:
            for new_post in new_fresh_posts_id:
                for post in posts:
                    if new_post == post["id"]:
                        new_posts.append(post)
                        break
            # print(f"список новых постов:{new_posts}")
            # извлекам данные из постов
            for post in new_posts:
                post_text = post["text"]
                post_id = post["id"]
                post_date = post["date"]
                # print(f"Отправляем пост с ID {post_id}")
                post_date = float(post_date)
                date_post = time.gmtime(post_date)
                date_post = time.strftime("%B %d %Y", date_post)
                text_post = post_text + '\n' + date_post
                #try:
                if "attachments" in post:
                    post = post["attachments"]
                    # Проверка на 1 или несколько фото/видео в посте
                    if len(post) == 1:
                        # Забираем фото
                        if post[0]["type"] == "photo":
                            # здесь хранится фото
                            post_photo = post[0]["photo"]["orig_photo"]["url"]
                            print(post_photo)
                            print(text_post)
                            async with aiohttp.ClientSession() as session:
                                async with session.get(post_photo) as resp:
                                    image_data = await resp.read()
                            photo = await photo_uploader.upload(
                                file_source=image_data,
                                peer_id=620705707  # ID получателя
                            )
                            # Отправляем пост с одним фото
                            await bot.api.messages.send(
                                peer_id=620705707,
                                message=text_post,
                                attachment=photo,  # Вложение (фото)
                                random_id=0  # Важно для избежания дублирования
                            )
                        # Забираем видео
                        elif post[0]["type"] == "video":
                            print("Видео пост")
                            ## формируем данные для составления запроса на получения ссылки на видео
                            # video_access_key = post[0]["video"]["access_key"]
                            # video_post_id = post[0]["video"]["id"]
                            # video_owner_id = post[0]["video"]["owner_id"]
                            # video_get_url = f"https://api.vk.com/method/video.get?videos=-{video_owner_id}_{video_post_id}" \
                            #                f"_{video_access_key}&access_token={vk_parse_token}&v=5.199"
                            # req = requests.get(video_get_url)
                            # res = req.json()
                            # video_url = res["response"]["items"][0]["player"]
                            # print(video_url)
                        else:
                            print("Либо линк, либо аудио, либо репост...")
                    else:
                        print("их больше одного")
                        if post[0]["type"] == "photo":
                            print("несколько фото")
                            # Создание экземпляра MediaGroupBuilder
                            attachments = []
                            for post_item_photo in post:
                                post_photo = post_item_photo["photo"]["orig_photo"]["url"]
                                async with aiohttp.ClientSession() as session:
                                    async with session.get(post_photo) as resp:
                                        image_data = await resp.read()
                                photo = await photo_uploader.upload(
                                    file_source=image_data,
                                    peer_id=620705707  # ID получателя
                                )
                                attachments.append(photo)
                            attachments_str = ",".join(attachments)
                            print(attachments_str)
                            # Отправляем пост с несколькими фото
                            await bot.api.messages.send(
                                peer_id=620705707,
                                message=text_post,
                                attachment=attachments_str,  # Вложение (фото)
                                random_id=0  # Важно для избежания дублирования
                            )
                        elif post[0]["type"] == "video":
                            print("Видео пост")
                        else:
                            print("Либо линк, либо аудио, либо репост...")
                #except Exception:
                print(f"Что-то пошло не так с постом ID {post_id}!")

# 1. Определяем группу состояний
class ParsingState(BaseStateGroup):
  WAITING_FOR_LINK = "waiting_for_link"

# 2. Ловим нажатие кнопки по payload и задаем состояние
@bot.on.message(payload_contains={"command": "set_parsing"})
async def hi_handler(message: Message):
    # Переводим пользователя в состояние ожидания ссылки
    await bot.state_dispenser.set(
        message.peer_id, ParsingState.WAITING_FOR_LINK
    )
    await message.answer("Скопируйте ссылку на сообщество и пришлите в чат)")

# 3. Ловим следующее сообщение пользователя в этом состоянии
@bot.on.message(state=ParsingState.WAITING_FOR_LINK)
async def link_handler(message: Message):
  # Сбрасываем состояние после получения данных
  await bot.state_dispenser.delete(message.peer_id)
  vk_group_id = message.text.split('/')[-1]
  with open(f"vk_groups/vk_groups.csv", mode="a", newline="", encoding="utf-8") as file:
      writer = csv.writer(file)
      # ВАЖНО: оборачиваем переменную в квадратные скобки [ ],
      # чтобы Python понял, что это одна ячейка, а не буквы слова
      writer.writerow([vk_group_id])
  await message.answer(f"Принято! {vk_group_id} добавлен в список для парсинга!")

bot.run_forever()