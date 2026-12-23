-- 将已有表从 MyISAM 转换为 InnoDB，并补回外键与级联删除。
--
-- 背景：某些本地 MySQL 的 default_storage_engine = MyISAM，
-- 若建表时未显式指定引擎，SQLAlchemy create_all 会建出 MyISAM 表，
-- 外键约束被静默忽略，删除会话时其消息会变成孤儿记录。
--
-- 用法（先备份数据）：
--   mysql -uroot -p deepseek_chat < db/migrate_innodb.sql
--
-- Docker 部署由 db/init.sql 直接建成 InnoDB，无需执行本脚本。

USE deepseek_chat;

-- 1) 清理孤儿数据（MyISAM 期间删除会话后残留的消息）
DELETE m FROM messages m
  LEFT JOIN conversations c ON m.conversation_id = c.id
  WHERE c.id IS NULL;

DELETE c FROM conversations c
  LEFT JOIN users u ON c.user_id = u.id
  WHERE u.id IS NULL;

-- 2) 转为 InnoDB
ALTER TABLE users         ENGINE=InnoDB;
ALTER TABLE conversations ENGINE=InnoDB;
ALTER TABLE messages      ENGINE=InnoDB;

-- 3) 补齐外键（MyISAM 阶段建表时被忽略的约束）
ALTER TABLE conversations
  ADD CONSTRAINT fk_conv_user FOREIGN KEY (user_id)
  REFERENCES users (id) ON DELETE CASCADE;

ALTER TABLE messages
  ADD CONSTRAINT fk_msg_conv FOREIGN KEY (conversation_id)
  REFERENCES conversations (id) ON DELETE CASCADE;

-- 4) 确保会话活跃时间在更新行时自动刷新（InnoDB 下 ON UPDATE 才会生效）
ALTER TABLE conversations
  MODIFY updated_at DATETIME NOT NULL
    DEFAULT CURRENT_TIMESTAMP
    ON UPDATE CURRENT_TIMESTAMP;

SELECT TABLE_NAME, ENGINE
  FROM information_schema.TABLES
  WHERE TABLE_SCHEMA = 'deepseek_chat';
